"""Sync jobs: copy / mirror (sync) / two-way (bisync) between two drive folders, on a schedule or on demand.

A job: {"id", "name", "src": "<drive>:<path>", "dst": "<drive>:<path>", "mode": "copy|sync|bisync",
        "every": "off|hourly|daily|weekly", "time": "HH:MM", "weekday": 0-6 (Monday = 0),
        "maxDelete": files (sync), "maxDeletePct": percent (bisync), "enabled", "created", "lastRun"}

- copy:   new and changed files go from src to dst; nothing is deleted.
- sync:   dst becomes a mirror of src: files that are only in dst are deleted (provider trash rules apply).
- bisync: changes on either side go to the other one (rclone bisync; the first run is a resync = union, newer wins).

Safety: every run of a sync job first does a dry run and refuses to start when it would delete more files than
the job's limit (rclone's MaxDelete is a second line: it stops *after* that many deletes). bisync uses rclone's own
percentage guard. A job whose drives are not online is skipped without any rclone call (offline drives never
trigger hanging rc calls). Runs are serialized per job with a lock file, so the launchd agent (`drivepinner
sync-due`, every 5 minutes) and "Run now" in the web UI never overlap. Each run appends one line to
sync-history.jsonl.
"""
import fcntl, json, os, re, time, uuid

import common as C

FILE = f"{C.CONF}/syncjobs.json"
HISTORY = f"{C.LOGDIR}/sync-history.jsonl"
LOCKS = f"{C.CONF}/sync-locks"
BISYNC_DIR = f"{C.CACHE_ROOT}/bisync"           # bisync listings (state between runs)
MODES = ("copy", "sync", "bisync")
EVERY = ("off", "hourly", "daily", "weekly")
LIST_MAX = 200                                   # file names kept per bucket in a preview/history entry
HASHED = ("drive", "dropbox", "onedrive", "box", "s3")   # listings carry hashes for free (as in ops.py)
TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


# ---------------------------------------------------------------- storage
def load():
    return [j for j in C.read_json(FILE, []) if isinstance(j, dict) and j.get("id")]


def save(jobs):
    C.write_json(FILE, jobs)


def get(jid):
    j = next((j for j in load() if j["id"] == jid), None)
    if not j:
        raise C.NotFound("syncUnknown")
    return j


def _update(jid, **fields):
    jobs = load()
    for j in jobs:
        if j["id"] == jid:
            j.update(fields)
    save(jobs)


def validate(body, old=None):
    """Clean a job from the web UI; raises C.UserError with a message key."""
    j = dict(old or {})
    for side in ("src", "dst"):
        d, rel = C.split_key(str(body.get(side, j.get(side, ""))))
        if d is None:
            raise C.UserError("syncPickFolders")
        j[side] = C.key_of(d, rel)
    (ds, rs), (dd, rd) = C.split_key(j["src"]), C.split_key(j["dst"])
    if ds["id"] == dd["id"] and (rs == rd or rs.startswith(rd + "/") or rd.startswith(rs + "/") or not rs or not rd):
        raise C.UserError("syncOverlap")
    mode = str(body.get("mode", j.get("mode", "copy")))
    every = str(body.get("every", j.get("every", "off")))
    tm = str(body.get("time", j.get("time", "03:00")))
    if mode not in MODES or every not in EVERY or not TIME_RE.match(tm):
        raise C.UserError("badRequest")
    try:
        wd = int(body.get("weekday", j.get("weekday", 0)))
        md = int(body.get("maxDelete", j.get("maxDelete", C.settings()["maxDelete"])))
        mp = int(body.get("maxDeletePct", j.get("maxDeletePct", 50)))
    except (TypeError, ValueError):
        raise C.UserError("badRequest") from None
    if not (0 <= wd <= 6 and 0 <= md <= 100000 and 1 <= mp <= 100):
        raise C.UserError("badRequest")
    name = str(body.get("name", j.get("name", ""))).strip()[:60]
    j.update(name=name, mode=mode, every=every, time=tm, weekday=wd, maxDelete=md, maxDeletePct=mp,
             enabled=bool(body.get("enabled", j.get("enabled", True))))
    j.setdefault("id", uuid.uuid4().hex[:8])
    j.setdefault("created", int(time.time()))
    return j


def upsert(body):
    jobs = load()
    old = next((j for j in jobs if j["id"] == body.get("id")), None)
    if body.get("id") and not old:
        raise C.NotFound("syncUnknown")
    j = validate(body, old)
    if old and (old["src"], old["dst"], old["mode"]) != (j["src"], j["dst"], j["mode"]):
        j.pop("bisyncReady", None)  # another pair or mode: bisync must start again with a resync
    jobs = [j if x["id"] == j["id"] else x for x in jobs] + ([] if old else [j])
    save(jobs)
    return j


def remove(jid):
    jobs = load()
    if not any(j["id"] == jid for j in jobs):
        raise C.NotFound("syncUnknown")
    save([j for j in jobs if j["id"] != jid])


# ---------------------------------------------------------------- schedule
def last_slot(j, now=None):
    """Start of the latest scheduled slot at or before now (epoch seconds), None when not scheduled."""
    if j.get("every", "off") == "off" or not j.get("enabled", True):
        return None
    now = now or time.time()
    lt = time.localtime(now)
    hh, mm = (int(x) for x in j.get("time", "03:00").split(":"))
    if j["every"] == "hourly":
        slot = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, lt.tm_hour, mm, 0, 0, 0, -1))
        return slot if slot <= now else slot - 3600
    slot = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, hh, mm, 0, 0, 0, -1))
    if j["every"] == "daily":
        return slot if slot <= now else slot - 86400
    back = (lt.tm_wday - int(j.get("weekday", 0))) % 7     # weekly
    slot -= back * 86400
    return slot if slot <= now else slot - 7 * 86400


def next_run(j, now=None):
    now = now or time.time()
    s = last_slot(j, now)
    if s is None:
        return None
    step = {"hourly": 3600, "daily": 86400, "weekly": 7 * 86400}[j["every"]]
    return int(s + step)


def due(j, now=None):
    """A slot passed since the last run (and since the job was made): run it once, missed slots are not repeated."""
    s = last_slot(j, now)
    return s is not None and max(j.get("lastRun") or 0, j.get("created") or 0) < s


# ---------------------------------------------------------------- history
def history(jid=None, n=50):
    out = []
    try:
        with open(HISTORY) as f:
            for line in f.readlines()[-2000:]:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if not jid or r.get("job") == jid:
                    out.append(r)
    except OSError:
        pass
    return out[-n:][::-1]


def _record(r):
    with open(HISTORY, "a") as f:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- running
def _lock(jid):
    os.makedirs(LOCKS, exist_ok=True)
    f = open(f"{LOCKS}/{jid}.lock", "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise C.UserError("syncBusy") from None
    return f


def _mode(d):
    return C.state().get(d["id"], {}).get("mode", "stopped")


def _rc_job(path, params, group, cancel, progress, limit=None):
    """Start an rc call async, poll it; returns (output, error). Stops the rclone job on cancel or time limit."""
    jid = C.rc(path, timeout=60, _async=True, _group=group, **params)["jobid"]
    t0 = time.time()
    try:
        while True:
            time.sleep(1)
            st = C.rc("job/status", timeout=10, jobid=jid)
            try:
                s = C.rc("core/stats", timeout=10, group=group)
                progress({"checks": s.get("checks", 0), "transfers": s.get("transfers", 0), "bytes": s.get("bytes", 0),
                          "deletes": s.get("deletes", 0), "elapsed": int(time.time() - t0)})
            except Exception:
                pass
            if st.get("finished"):
                return st.get("output") or {}, st.get("error") or ""
            if cancel() or (limit and time.time() - t0 > limit):
                C.rc("job/stop", timeout=10, jobid=jid)
                return {}, "canceled" if cancel() else C.msg("timeBudget", min=int(limit // 60))
    finally:
        try:
            C.rc("core/stats-delete", timeout=10, group=group)
        except Exception:
            pass


def _buckets(combined, mode):
    """rclone combined report -> what changes: add (new at destination), update, delete, keep (only at destination,
    copy leaves it), error. For bisync (a check of both sides) + = only in A, - = only in B."""
    names = {"+": "add", "*": "update", "-": "keep" if mode == "copy" else "delete", "!": "error"}
    if mode == "bisync":
        names = {"+": "toB", "-": "toA", "*": "update", "!": "error"}
    out = {"counts": dict.fromkeys(names.values(), 0)}
    for v in names.values():
        out[v] = []
    for line in combined or []:
        b = names.get(line[:1])
        if b:
            out["counts"][b] += 1
            if len(out[b]) < LIST_MAX:
                out[b].append(line[2:])
    return out


def _sync_call(j, ds, rs, dd, rd, dry, report=True):
    fs_a, fs_b = C.fs_of(ds, rs), C.fs_of(dd, rd)
    if j["mode"] == "bisync":
        p = {"path1": fs_a, "path2": fs_b, "dryRun": dry, "maxDelete": int(j.get("maxDeletePct", 50)),
             "conflictResolve": "newer", "resilient": True, "recover": True, "workdir": BISYNC_DIR}
        if not j.get("bisyncReady"):  # first run: union of both sides, newer wins (resyncMode alone also means resync)
            p.update(resync=True, resyncMode="newer")
        return "sync/bisync", p
    cfg = {"DryRun": dry}
    if j["mode"] == "sync" and not dry:  # a dry run shows the whole plan; the guard is checked against it
        cfg["MaxDelete"] = int(j.get("maxDelete", 0))
    if ds.get("provider") == dd.get("provider") and ds.get("provider") in HASHED:
        cfg["CheckSum"] = True  # same hash on both sides: compare contents, not size + modification time
    return f"sync/{j['mode']}", {"srcFs": fs_a, "dstFs": fs_b, "combined": report, "_config": cfg}


def execute(jid, dry=False, trigger="manual", cancel=lambda: False, progress=lambda p: None):
    """Run (or preview, dry=True) one job; blocking. Returns the history record (also appended to the history)."""
    j = get(jid)
    rec = {"job": jid, "at": int(time.time()), "trigger": trigger, "dry": dry, "mode": j["mode"],
           "src": j["src"], "dst": j["dst"], "status": "running", "error": ""}
    (ds, rs), (dd, rd) = C.split_key(j["src"]), C.split_key(j["dst"])
    if ds is None or dd is None:
        rec.update(status="error", msg="syncUnknownDrive", error=C.msg("syncUnknownDrive"))
        return _finish(j, rec)
    off = [d["name"] for d in (ds, dd) if _mode(d) != "online"]
    if off:  # no rc call at all: a mount of an unreachable provider could block for minutes
        rec.update(status="skipped", msg="syncOffline", params={"names": ", ".join(off)},
                   error=C.msg("syncOffline", names=", ".join(off)))
        return _finish(j, rec)
    lockf = _lock(jid)
    group = f"dp-sync-{jid}-{int(time.time())}"
    try:
        secs = int(C.settings()["scanMaxMinutes"]) * 60   # previews and checks are bounded like scans; real runs are not
        if j["mode"] == "bisync":
            # what differs now (read-only check) + rclone's own bisync dry run for the plan and its guards
            out, err = _rc_job("operations/check", {"srcFs": C.fs_of(ds, rs), "dstFs": C.fs_of(dd, rd), "combined": True},
                               group + "-chk", cancel, progress, secs)
            if err and not re.search(r"differences? found|not found in", err):
                rec.update(status="canceled" if err == "canceled" else "error", error=err)
                return _finish(j, rec)
            rec["changes"] = _buckets(out.get("combined"), "bisync")
            path, params = _sync_call(j, ds, rs, dd, rd, dry)
            out, err = _rc_job(path, params, group, cancel, progress, secs if dry else None)
        else:
            if not dry and j["mode"] == "sync":
                # max-delete guard: count the deletes of a dry run first and refuse before anything changes
                path, params = _sync_call(j, ds, rs, dd, rd, True)
                out, err = _rc_job(path, params, group + "-pre", cancel, progress, secs)
                if err:
                    rec.update(status="canceled" if err == "canceled" else "error", error=err)
                    return _finish(j, rec)
                pre = _buckets(out.get("combined"), "sync")
                if pre["counts"]["delete"] > int(j.get("maxDelete", 0)):
                    rec.update(status="blocked", changes=pre, msg="syncDeleteGuard",
                               params={"n": pre["counts"]["delete"], "max": int(j.get("maxDelete", 0))},
                               error=C.msg("syncDeleteGuard", n=pre["counts"]["delete"], max=int(j.get("maxDelete", 0))))
                    return _finish(j, rec)
            path, params = _sync_call(j, ds, rs, dd, rd, dry)
            out, err = _rc_job(path, params, group, cancel, progress, secs if dry else None)
            rec["changes"] = _buckets(out.get("combined"), j["mode"])
        if err:
            rec.update(status="canceled" if err == "canceled" else "error", error=err[:500])
        else:
            rec["status"] = "done"
            if j["mode"] == "bisync" and not dry:
                _update(jid, bisyncReady=True)
    except C.UserError:
        raise
    except Exception as e:
        rec.update(status="error", error=str(e)[:500])
    finally:
        lockf.close()
    return _finish(j, rec)


def _finish(j, rec):
    rec["finished"] = int(time.time())
    _record(rec)
    if not rec["dry"]:
        _update(j["id"], lastRun=rec["at"], lastStatus=rec["status"])
    if rec["trigger"] == "schedule" and rec["status"] in ("error", "blocked"):
        C.notify(C.msg("syncFailedT", name=label(j)), rec["error"][:200], "error")
    return rec


def label(j):
    def side(k):
        d, rel = C.split_key(k)
        return f"{d['name']}:/{rel}" if d else k
    return j.get("name") or f"{side(j['src'])} {'↔' if j.get('mode') == 'bisync' else '→'} {side(j['dst'])}"


def run_due(now=None):
    """launchd (`drivepinner sync-due`): run every enabled job whose scheduled slot passed. Returns the records."""
    out = []
    for j in load():
        if not due(j, now):
            continue
        try:
            out.append(execute(j["id"], trigger="schedule"))
        except C.UserError as e:  # running already ("Run now" in the web UI): that run counts
            C.log(f"sync {j['id']}: {e}")
    return out


def public(j):
    last = history(j["id"], 1)
    return j | {"label": label(j), "next": next_run(j), "last": last[0] if last else None}
