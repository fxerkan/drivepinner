"""DrivePinner background operations for the web UI: copy/move/delete jobs, folder compare, drive scans
(storage analyzer: large files, junk, duplicates) and global search.

Rules shared with web.py:
- everything goes through the rclone RC API (never a mount), and an offline drive is never asked anything;
- every long operation runs in a background thread, reports progress, can be cancelled and is bounded
  (settings scanMaxFiles / scanMaxMinutes);
- a delete or move never removes more files than settings.maxDelete, whatever the client sends.
"""
import json, os, re, threading, time, uuid
from collections import OrderedDict, deque

import common as C

WEB_CACHE = f"{C.CACHE_ROOT}/web"
JOBS_FILE = f"{WEB_CACHE}/jobs.json"
os.makedirs(WEB_CACHE, exist_ok=True)

# web.py sets this: called with drive-relative keys whose listings/sizes changed (drop caches)
on_changed = lambda keys: None

JUNK_RE = re.compile(r"^(\.DS_Store|\._.*|~\$.*|Thumbs\.db|desktop\.ini|\.~lock\..*#?)$", re.I)
HASHED = ("drive", "dropbox", "onedrive", "box", "s3")   # backends whose listings carry hashes for free


def mode(d):
    return C.state().get(d["id"], {}).get("mode", "stopped")


def need_online(*ds):
    for d in ds:
        if mode(d) != "online":
            raise C.UserError("notOnline", name=d["name"])


def key_parts(key):
    d, rel = C.split_key(str(key))
    if d is None:
        raise C.NotFound("unknownPath", key=key)
    return d, rel


def join(a, b):
    return f"{a}/{b}" if a else b


def parent(rel):
    return rel.rsplit("/", 1)[0] if "/" in rel else ""


# ---------------------------------------------------------------- jobs (persisted, shown in Activity)
JOBS, JOBS_LOCK = OrderedDict(), threading.Lock()
for _j in C.read_json(JOBS_FILE, []):
    if _j.get("status") == "running":
        _j.update(status="error", error=C.msg("interrupted"))
    JOBS[_j["id"]] = _j


def _save_jobs():
    with JOBS_LOCK:
        snap = [dict(j) for j in JOBS.values() if not j.get("ephemeral")][-50:]
    for j in snap:
        j.pop("_cancel", None)
    tmp = f"{JOBS_FILE}.{threading.get_ident()}.tmp"
    with open(tmp, "w") as f:
        json.dump(snap, f)
    os.replace(tmp, JOBS_FILE)


def new_job(kind, label, **extra):
    j = {"id": uuid.uuid4().hex[:10], "kind": kind, "label": label, "status": "running", "created": int(time.time()),
         "finished": None, "error": "", "progress": {}, "result": None, **extra}
    with JOBS_LOCK:
        JOBS[j["id"]] = j
        while len(JOBS) > 60:
            JOBS.popitem(last=False)
    _save_jobs()
    return j


def finish(j, status="done", error=""):
    j.update(status=status, error=str(error)[:500], finished=int(time.time()))
    if isinstance(error, C._Keyed):  # the web UI shows it in its own language
        j.update(msg=error.key, params=error.params)
    _save_jobs()


def public(j):
    return {k: v for k, v in j.items() if not k.startswith("_")}


def jobs(kind=None):
    with JOBS_LOCK:
        return [public(j) for j in reversed(JOBS.values()) if not kind or j["kind"] == kind]


def job(jid):
    with JOBS_LOCK:
        return JOBS.get(jid)


def cancel(jid):
    j = job(jid)
    if not j or j["status"] != "running":
        raise C.NotFound("noRunningJob")
    j["_cancel"] = True
    if j.get("group"):
        try:
            C.rc("job/stopgroup", timeout=10, group=j["group"])
        except Exception:
            pass
    return True


def budget():
    s = C.settings()
    return int(s["scanMaxFiles"]), int(s["scanMaxMinutes"]) * 60


# ---------------------------------------------------------------- counting (deletion safety)
def count_item(d, rel):
    """(files, bytes, isDir) of a drive item, from the provider (a folder is counted recursively)."""
    if not rel:
        raise C.UserError("wholeDriveMove")
    st = C.rc("operations/stat", timeout=60, fs=d["remote"], remote=rel).get("item")
    if not st:
        raise C.NotFound("itemMissing", rel=rel)
    if not st.get("IsDir"):
        return 1, max(0, st.get("Size", 0)), False
    sz = C.rc("operations/size", timeout=300, fs=C.fs_of(d, rel))
    return int(sz.get("count", 0)), int(sz.get("bytes", 0)), True


def preview(keys):
    """What a delete/move of these items would remove from their drives; enforced against settings.maxDelete."""
    if not keys or len(keys) > 1000:
        raise C.UserError("selectCount")
    out, missing, files, size = [], [], 0, 0
    for k in keys:
        d, rel = key_parts(k)
        need_online(d)
        try:
            n, b, is_dir = count_item(d, rel)
        except LookupError:  # already gone (e.g. a stale scan result): nothing to delete or move
            missing.append(k); continue
        out.append({"key": k, "files": n, "bytes": b, "isDir": is_dir})
        files += n; size += b
    if missing:
        _forget_deleted(missing)
    if not out:
        raise C.NotFound("noneExist")
    cap = int(C.settings()["maxDelete"])
    return {"items": out, "missing": missing, "files": files, "bytes": size, "cap": cap, "overCap": files > cap}


def check_confirmed(keys, confirm_files):
    p = preview(keys)
    if p["overCap"]:
        raise C.OverLimit("deleteCap", files=p["files"], cap=p["cap"])
    if confirm_files is None or int(confirm_files) != p["files"]:
        raise C.UserError("selectionChanged")
    return p


# ---------------------------------------------------------------- copy / move / delete through async rc jobs
def _run_rc_jobs(j, calls, changed):
    """Start rc calls with _async in one stats group, follow job/status + core/stats until all finished."""
    group = j["group"] = f"dp-{j['id']}"
    ids, errors = [], []
    for path, params in calls:
        if j.get("_cancel"):
            break
        try:
            ids.append(C.rc(path, timeout=60, _async=True, _group=group, **params)["jobid"])
        except Exception as e:
            errors.append(str(e)[:200])
    done = set()
    while len(done) < len(ids):
        time.sleep(1)
        for i in ids:
            if i in done:
                continue
            try:
                st = C.rc("job/status", timeout=10, jobid=i)
            except Exception as e:
                st = {"finished": "not found" in str(e).lower(), "error": str(e)[:200]}
            if st.get("finished"):
                done.add(i)
                if st.get("error"):
                    errors.append(str(st["error"])[:200])
        try:
            s = C.rc("core/stats", timeout=10, group=group)
            j["progress"] = {"bytes": s.get("bytes", 0), "totalBytes": s.get("totalBytes", 0), "speed": s.get("speed", 0),
                             "transfers": s.get("transfers", 0), "totalTransfers": s.get("totalTransfers", 0),
                             "deletes": s.get("deletes", 0), "errors": s.get("errors", 0), "jobsDone": len(done), "jobs": len(ids)}
        except Exception:
            pass
    try:
        on_changed(changed)
    except Exception:
        pass
    if j.get("_cancel"):
        finish(j, "canceled")
    elif errors:
        finish(j, "error", "; ".join(errors[:3]))
    else:
        finish(j)
    try:
        C.rc("core/stats-delete", timeout=5, group=group)
    except Exception:
        pass


def _vfs_refresh(d, rels):
    """Tell the drive's mount that these folders changed (rclone's dir cache is long-lived)."""
    for rel in set(rels):
        try:
            C.rc("vfs/refresh", timeout=30, fs=d["remote"], **({"dir": rel} if rel else {}))
        except Exception:
            pass


def transfer(op, keys, dest_key, confirm_files=None):
    """Copy or move items (files or folders) into a folder of any drive, as one background job."""
    if op not in ("copy", "move"):
        raise C.UserError("badOp")
    dd, drel = key_parts(dest_key)
    srcs = [key_parts(k) for k in keys]
    if not srcs or len(srcs) > 1000:
        raise C.UserError("selectCount")
    need_online(dd, *[d for d, _ in srcs])
    if drel:
        st = C.rc("operations/stat", timeout=60, fs=dd["remote"], remote=drel).get("item")
        if not st or not st.get("IsDir"):
            raise C.NotFound("destMissing")
    names = {}
    for d, rel in srcs:
        if not rel:
            raise C.UserError("wholeDriveCopy")
        if d["remote"] == dd["remote"] and (drel == rel or drel.startswith(rel + "/")):
            raise C.UserError("intoItself", rel=rel)
        if d["remote"] == dd["remote"] and parent(rel) == drel:
            raise C.UserError("alreadyHere", rel=rel)
        n = rel.rsplit("/", 1)[-1]
        if n.lower() in names:
            raise C.UserError("sameName", name=n)
        names[n.lower()] = n
    existing = {e["Name"].lower() for e in C.rc("operations/list", timeout=60, fs=dd["remote"], remote=drel,
                                                   opt={"noMimeType": True, "noModTime": True}).get("list", [])}
    clash = sorted(names[n] for n in names if n in existing)
    if clash:
        raise C.Exists("existsAtDest", names=", ".join(clash[:5]))
    if op == "move":
        p = check_confirmed(keys, confirm_files)
    else:
        p = {"files": None, "bytes": None}
    calls, changed, refresh = [], [C.key_of(dd, drel)], {}
    for d, rel in srcs:
        n = rel.rsplit("/", 1)[-1]
        is_dir = (C.rc("operations/stat", timeout=60, fs=d["remote"], remote=rel).get("item") or {}).get("IsDir")
        if is_dir:
            calls.append((f"sync/{op}", {"srcFs": C.fs_of(d, rel), "dstFs": C.fs_of(dd, join(drel, n)),
                                         "createEmptySrcDirs": True, **({"deleteEmptySrcDirs": True} if op == "move" else {})}))
        else:
            calls.append((f"operations/{op}file", {"srcFs": d["remote"], "srcRemote": rel, "dstFs": dd["remote"],
                                                   "dstRemote": join(drel, n)}))
        if op == "move":
            changed += [C.key_of(d, parent(rel)), C.key_of(d, rel)]
            refresh.setdefault(d["id"], (d, []))[1].append(parent(rel))
    refresh.setdefault(dd["id"], (dd, []))[1].append(drel)
    label = f"{len(srcs)} → {dd['name']}:/{drel}"
    j = new_job(op, label, items=keys[:50], dest=dest_key, files=p["files"], bytes=p["bytes"])

    def run():
        _run_rc_jobs(j, calls, changed)
        if op == "move":  # sync/move leaves the (now empty) source folder itself behind
            for d, rel in srcs:
                try:
                    C.rc("operations/rmdirs", timeout=60, fs=d["remote"], remote=rel, leaveRoot=False)
                except Exception:
                    pass
        for d, rels in refresh.values():
            _vfs_refresh(d, rels)
        if op == "move":
            _forget_deleted(keys)
    threading.Thread(target=run, daemon=True).start()
    return public(j)


def delete(keys, confirm_files):
    """Delete items (provider trash rules apply), refusing more than settings.maxDelete files in total."""
    p = check_confirmed(keys, confirm_files)
    keys = [it["key"] for it in p["items"]]
    calls, changed, refresh = [], [], {}
    for it in p["items"]:
        d, rel = key_parts(it["key"])
        if it["isDir"]:
            calls.append(("operations/purge", {"fs": d["remote"], "remote": rel}))
        else:
            calls.append(("operations/deletefile", {"fs": d["remote"], "remote": rel}))
        changed += [C.key_of(d, parent(rel)), it["key"]]
        refresh.setdefault(d["id"], (d, []))[1].append(parent(rel))
    j = new_job("delete", f"{len(keys)}", items=keys[:50], files=p["files"], bytes=p["bytes"])

    def run():
        _run_rc_jobs(j, calls, changed)
        for d, rels in refresh.values():
            _vfs_refresh(d, rels)
        _forget_deleted(keys)
    threading.Thread(target=run, daemon=True).start()
    return public(j)


# ---------------------------------------------------------------- compare two folders (read-only)
def compare(a_key, b_key):
    da, ra = key_parts(a_key)
    db, rb = key_parts(b_key)
    need_online(da, db)
    if a_key == b_key:
        raise C.UserError("pickTwo")
    j = new_job("compare", f"{da['name']}:/{ra} ↔ {db['name']}:/{rb}", a=a_key, b=b_key)
    j["group"] = f"dp-{j['id']}"

    def run():
        _, secs = budget()
        try:
            jid = C.rc("operations/check", timeout=60, _async=True, _group=j["group"], srcFs=C.fs_of(da, ra),
                       dstFs=C.fs_of(db, rb), combined=True, match=True)["jobid"]
        except Exception as e:
            return finish(j, "error", e)
        t0 = time.time()
        while True:
            time.sleep(1)
            st = C.rc("job/status", timeout=10, jobid=jid)
            try:
                s = C.rc("core/stats", timeout=10, group=j["group"])
                j["progress"] = {"checks": s.get("checks", 0), "totalChecks": s.get("totalChecks", 0), "elapsed": int(time.time() - t0)}
            except Exception:
                pass
            if st.get("finished"):
                break
            if j.get("_cancel") or time.time() - t0 > secs:
                C.rc("job/stop", timeout=10, jobid=jid)
                return finish(j, "canceled" if j.get("_cancel") else "error",
                              "" if j.get("_cancel") else C.msg("timeBudget", min=secs // 60))
        out = st.get("output") or {}
        buckets = {"onlyA": [], "onlyB": [], "differ": [], "same": [], "error": []}
        sym = {"+": "onlyA", "-": "onlyB", "*": "differ", "=": "same", "!": "error"}
        counts = dict.fromkeys(buckets, 0)
        for line in out.get("combined") or []:
            b = sym.get(line[:1])
            if b:
                counts[b] += 1
                if len(buckets[b]) < 1000:
                    buckets[b].append(line[2:])
        j["result"] = {"counts": counts, **buckets, "hashType": out.get("hashType") or "", "status": out.get("status", "")}
        # check reports "N differences found" as an error: that is the answer, not a failure
        err = st.get("error", "")
        finish(j, "error" if err and not re.search(r"differences? found|not found in", err) else "done",
               "" if re.search(r"differences? found|not found in", err or "") else err)
    threading.Thread(target=run, daemon=True).start()
    return public(j)


# ---------------------------------------------------------------- drive scan (index for large files, junk, duplicates, search)
INDEX = {}            # drive id -> loaded index (lazy)
SCAN = {}             # drive id -> running scan job


def index_file(did):
    return f"{WEB_CACHE}/index-{re.sub(r'[^\w.-]', '_', did)}.json"


def load_index(did):
    if did not in INDEX:
        INDEX[did] = C.read_json(index_file(did), None)
    return INDEX[did]


def _pick_hash(h):
    if not h:
        return ""
    for t in ("md5", "sha1", "sha256", "dropbox", "quickxor"):
        if h.get(t):
            return f"{t}:{h[t]}"
    return ""


def scan(did, root=""):
    """Walk a drive folder by folder (parallel, bounded, cancellable) and keep a file index on disk."""
    d = C.drive(did)
    if not d:
        raise C.NotFound("unknownDrive")
    need_online(d)
    root = C.clean_rel(root) or ""
    if SCAN.get(did) and SCAN[did]["status"] == "running":
        return public(SCAN[did])
    j = new_job("scan", d["name"], drive=did, root=root)
    SCAN[did] = j
    max_files, secs = budget()
    showhash = d.get("provider") in HASHED

    def run():
        q, lock = deque([root]), threading.Lock()
        files, folders, busy = [], [0], [0]
        size = [0]
        t0, why = time.time(), [""]
        errs = []

        def worker():
            while True:
                with lock:
                    if j.get("_cancel") or why[0]:
                        return
                    if not q:
                        if not busy[0]:
                            return
                        rel = None
                    else:
                        rel = q.popleft(); busy[0] += 1
                if rel is None:
                    time.sleep(0.1); continue
                try:
                    if mode(d) != "online":
                        raise RuntimeError(C.msg("wentOffline"))
                    items = C.rc("operations/list", timeout=120, fs=d["remote"], remote=rel,
                                 opt={"noMimeType": True, "showHash": showhash}).get("list", [])
                except Exception as e:
                    items = []
                    with lock:
                        errs.append(f"{rel or '/'}: {str(e)[:150]}")
                        if "offline" in str(e):
                            why[0] = "offline"
                with lock:
                    busy[0] -= 1; folders[0] += 1
                    for it in items:
                        if it.get("IsDir"):
                            q.append(it["Path"])
                        else:
                            files.append([it["Path"], it.get("Size", 0), it.get("ModTime", "")[:19], _pick_hash(it.get("Hashes"))])
                            size[0] += max(0, it.get("Size", 0))
                    if len(files) >= max_files:
                        why[0] = why[0] or f"files:{max_files}"
                    elif time.time() - t0 > secs:
                        why[0] = why[0] or f"time:{secs // 60}"
                    j["progress"] = {"folders": folders[0], "files": len(files), "bytes": size[0], "queued": len(q),
                                     "elapsed": int(time.time() - t0)}

        ts = [threading.Thread(target=worker, daemon=True) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        idx = {"drive": did, "root": root, "at": int(time.time()), "complete": not why[0] and not j.get("_cancel"),
               "truncated": why[0] or ("canceled" if j.get("_cancel") else ""), "folders": folders[0],
               "bytes": size[0], "errors": errs[:20], "files": files}
        if not (j.get("_cancel") and load_index(did)):  # a canceled rescan keeps the previous index
            tmp = index_file(did) + ".tmp"
            with open(tmp, "w") as f:
                json.dump(idx, f)
            os.replace(tmp, index_file(did))
            INDEX[did] = idx
        j["result"] = {"files": len(files), "folders": folders[0], "bytes": size[0], "truncated": idx["truncated"],
                       "errors": len(errs)}
        finish(j, "canceled" if j.get("_cancel") else "done", "; ".join(errs[:2]) if errs and not files else "")
    threading.Thread(target=run, daemon=True).start()
    return public(j)


def _forget_deleted(keys):
    """Drop deleted items from the scan indexes so the junk list does not show them again."""
    by = {}
    for k in keys:
        d, rel = C.split_key(k)
        if d:
            by.setdefault(d["id"], []).append(rel)
    for did, rels in by.items():
        idx = load_index(did)
        if not idx:
            continue
        idx["files"] = [f for f in idx["files"] if not any(f[0] == r or f[0].startswith(r + "/") for r in rels)]
        with open(index_file(did), "w") as f:
            json.dump(idx, f)


def index_info(did):
    idx = load_index(did)
    if not idx:
        return None
    return {k: idx[k] for k in ("at", "complete", "truncated", "folders", "bytes", "root")} | {"files": len(idx["files"])}


def report(did, limit=200):
    """Large files + junk of one scanned drive."""
    idx = load_index(did)
    if not idx:
        return {"indexed": None, "large": [], "junk": [], "junkBytes": 0, "junkCount": 0}
    fs = idx["files"]
    large = sorted((f for f in fs if f[1] > 0), key=lambda f: -f[1])[:limit]
    junk = [f for f in fs if JUNK_RE.match(f[0].rsplit("/", 1)[-1]) or f[1] == 0]
    shape = lambda f, why="": {"key": C.key_of({"id": did}, f[0]), "path": f[0], "size": f[1], "mtime": f[2], "why": why}
    junk_out = [shape(f, "empty" if f[1] == 0 and not JUNK_RE.match(f[0].rsplit("/", 1)[-1]) else "junk") for f in junk]
    return {"indexed": index_info(did), "large": [shape(f) for f in large],
            "junk": junk_out[:1000], "junkCount": len(junk_out), "junkBytes": sum(max(0, f[1]) for f in junk)}


def duplicates(min_size=1, limit=300):
    """Groups of identical files across every scanned drive: same hash (sure), else same name + size (likely)."""
    by_hash, by_ns = {}, {}
    for d in C.drives(False):
        idx = load_index(d["id"])
        if not idx:
            continue
        for path, size, mtime, h in idx["files"]:
            if size < min_size:
                continue
            e = {"key": C.key_of(d, path), "drive": d["id"], "path": path, "size": size, "mtime": mtime, "hash": h}
            if h:
                by_hash.setdefault(h, []).append(e)
            by_ns.setdefault((path.rsplit("/", 1)[-1].lower(), size), []).append(e)
    groups, seen = [], set()
    for h, es in by_hash.items():
        if len(es) > 1:
            groups.append({"match": "hash", "hashType": h.split(":")[0], "size": es[0]["size"], "items": es})
            seen.update(e["key"] for e in es)
    for (name, size), es in by_ns.items():
        rest = [e for e in es if e["key"] not in seen]
        # files that share a hash type and still differ are not duplicates; only compare across hash kinds
        kinds = {(e["hash"] or "none").split(":")[0] for e in rest}
        if len(rest) > 1 and (len(kinds) > 1 or kinds == {"none"}):
            groups.append({"match": "name", "hashType": "", "size": size, "items": rest})
    for g in groups:
        g["waste"] = g["size"] * (len(g["items"]) - 1)
    groups.sort(key=lambda g: -g["waste"])
    scanned = {d["id"]: index_info(d["id"]) for d in C.drives(False) if load_index(d["id"])}
    return {"scanned": scanned, "groups": groups[:limit], "groupCount": len(groups),
            "waste": sum(g["waste"] for g in groups)}


# ---------------------------------------------------------------- global search
def search_cached(q, browse_cache, limit=300):
    """Names containing q, from cached folder listings and scan indexes (instant, works offline)."""
    ql, out, seen = q.lower(), [], set()
    for key, hit in list(browse_cache.items()):
        d, rel = C.split_key(key)
        if d is None:
            continue
        for it in hit.get("items", []):
            if ql in it["Name"].lower():
                k = C.key_of(d, it["Path"])
                if k not in seen:
                    seen.add(k)
                    out.append({"key": k, "drive": d["id"], "path": it["Path"], "isDir": it.get("IsDir", False),
                                "size": it.get("Size", 0), "mtime": it.get("ModTime", "")[:19], "src": "listing"})
    for d in C.drives(False):
        idx = load_index(d["id"])
        for path, size, mtime, _ in (idx or {}).get("files", []):
            if ql in path.rsplit("/", 1)[-1].lower():
                k = C.key_of(d, path)
                if k not in seen:
                    seen.add(k)
                    out.append({"key": k, "drive": d["id"], "path": path, "isDir": False, "size": size, "mtime": mtime, "src": "index"})
    out.sort(key=lambda e: (e["path"].count("/"), e["path"].lower()))
    return out[:limit], len(out)


def _glob_escape(s):
    return re.sub(r"([\\*?\[\]{}])", r"\\\1", s)


def search_live(q, limit=500):
    """Ask every online drive (operations/list, recursive, include filter), bounded by the scan time budget."""
    q = q.strip()
    if len(q) < 2:
        raise C.UserError("minChars")
    ds = [d for d in C.drives() if mode(d) == "online"]
    j = new_job("search", q, q=q, drives=[d["id"] for d in ds])
    j["group"] = f"dp-{j['id']}"
    _, secs = budget()
    secs = min(secs, 180)

    def run():
        rcj, res, per = {}, [], {}
        for d in ds:
            try:
                rcj[d["id"]] = C.rc("operations/list", timeout=30, _async=True, _group=j["group"], fs=d["remote"], remote="",
                                    opt={"recurse": True, "noMimeType": True},
                                    _filter={"IncludeRule": [f"*{_glob_escape(q)}*"], "IgnoreCase": True})["jobid"]
            except Exception as e:
                per[d["id"]] = "error: " + str(e)[:150]
        t0 = time.time()
        while len(per) < len(ds):
            time.sleep(1)
            for d in ds:
                if d["id"] in per:
                    continue
                st = C.rc("job/status", timeout=10, jobid=rcj[d["id"]])
                if st.get("finished"):
                    if st.get("error"):
                        per[d["id"]] = "error: " + str(st["error"])[:150]
                        continue
                    # rclone returns every folder it walked: keep only names that really match
                    items = [it for it in (st.get("output") or {}).get("list", []) if q.lower() in it["Name"].lower()]
                    per[d["id"]] = f"{len(items)}"
                    for it in items:
                        res.append({"key": C.key_of(d, it["Path"]), "drive": d["id"], "path": it["Path"], "isDir": it.get("IsDir", False),
                                    "size": it.get("Size", 0), "mtime": it.get("ModTime", "")[:19], "src": "live"})
                elif j.get("_cancel") or time.time() - t0 > secs or mode(d) != "online":
                    try:
                        C.rc("job/stop", timeout=10, jobid=rcj[d["id"]])
                    except Exception:
                        pass
                    per[d["id"]] = "canceled" if j.get("_cancel") else "timeout"
            j["progress"] = {"drivesDone": len(per), "drives": len(ds), "found": len(res), "elapsed": int(time.time() - t0)}
        res.sort(key=lambda e: (e["path"].count("/"), e["path"].lower()))
        j["result"] = {"items": res[:limit], "total": len(res), "perDrive": per}
        finish(j, "canceled" if j.get("_cancel") else "done")
    threading.Thread(target=run, daemon=True).start()
    return public(j)


def index_tree(did, rel):
    """Folder sizes two levels below rel from the scan index: {child: {"bytes", "count", "isDir", "kids": {grand: bytes}}}."""
    idx = load_index(did)
    if not idx:
        return None, None
    pre = rel + "/" if rel else ""
    out = {}
    for path, size, _, _ in idx["files"]:
        if not path.startswith(pre):
            continue
        parts = path[len(pre):].split("/")
        c = out.setdefault(parts[0], {"bytes": 0, "count": 0, "isDir": len(parts) > 1, "kids": {}})
        c["bytes"] += max(0, size); c["count"] += 1
        if len(parts) > 1:
            c["kids"][parts[1]] = c["kids"].get(parts[1], 0) + max(0, size)
    return out, index_info(did)
