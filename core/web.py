"""DrivePinner web UI (launchd com.fxerkan.drivepinner.web): http://127.0.0.1:<WEB_PORT>/ (5590 by default).

Multi-drive dashboard: overview, explorer over every drive, offline list, activity, stats, issues, drives, settings.
Data comes from the rclone RC API of the service, the service's state.json, DrivePinner's list files and logs.
Remote facts always come through RC, local facts from rclone's cache dirs: the web UI never walks a mount
(walking a cloud folder over NFS starves Finder, and an offline drive must never make a request hang).
Pin/unpin/open requests go to the same queue the Finder extension uses (`drivepinner queue` does the work).

LAN access (settings.lanAccess): also listens on 0.0.0.0; every non-loopback request needs a signed-in session
(username + password, core/auth.py; the account is created in Settings on the Mac) or the LAN token (cookie set by
the QR code link /?t=<token> in Settings, or the X-DP-Lan header).

Docker edition (C.CONTAINER): listens on 0.0.0.0 only, any Host is accepted and every request from outside the
container needs a signed-in session; the first visit creates the account ("Create your DrivePinner account"), or
DRIVEPINNER_USER + DRIVEPINNER_PASSWORD preseed it. The access token (DRIVEPINNER_TOKEN, or one generated once into
<config>/web-token) stays as a recovery / API method: /?t=<token> or the X-DP-Lan header. Signed-in users manage
drives like the Mac user does locally.
"""
import copy, hashlib, json, os, platform, re, secrets, shutil, socket, subprocess, sys, tempfile, threading, time, unicodedata, urllib.parse, uuid
from collections import OrderedDict, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
import auth
import cli
import ops
import organize
import serves
import svccontrol
import syncjobs
import wizard

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE_FILE = os.path.join(HERE, "web", "index.html")
LOGO_FILES = (os.path.join(HERE, "web", "logo.svg"), os.path.join(os.path.dirname(HERE), "assets", "logo.svg"))
ICON_FILES = (os.path.join(HERE, "web", "icon.png"), os.path.join(os.path.dirname(HERE), "assets", "icon.png"))
PROVIDER_DIR = os.path.join(HERE, "web", "providers")
VERSION_FILE = os.path.join(os.path.dirname(HERE), "VERSION")   # repo root, or Contents/Resources in the app
PORT = C.WEB_PORT
ISOLATED = bool(os.environ.get("DRIVEPINNER_ROOT"))
# Docker on a NAS desktop (FygoOS...) that opens apps in its own windows: "same-host" lets pages of this host name,
# on any port, show DrivePinner in a frame. Off by default; no other site can ever frame it.
FRAME_SAME_HOST = os.environ.get("DRIVEPINNER_FRAME", "").strip().lower() == "same-host"
WEB_CACHE = f"{C.CACHE_ROOT}/web"
DIRSIZE_FILE = f"{WEB_CACHE}/dirsizes.json"
BROWSE_CACHE_FILE = f"{WEB_CACHE}/browse.json"
ABOUT_FILE = f"{WEB_CACHE}/about.json"
THUMBS = f"{WEB_CACHE}/thumbs"
os.makedirs(THUMBS, exist_ok=True)
BROWSE_TTL = 300            # seconds a folder listing is served from cache before asking the provider again
LOGS = {"rclone": C.LOG_RCLONE, "drivepinner": C.LOG_APP}
ERR_RE = re.compile(r"\b(ERROR|CRITICAL)\b")
SECRET_RE = re.compile(r"(pass|token|key)=[^&\s]+", re.I)
TOKEN = secrets.token_urlsafe(24)  # CSRF token for POSTs, embedded in the page
ACCESS_TOKEN_FILE = f"{C.CONF}/web-token"


def version():
    try:
        return open(VERSION_FILE).read().strip()
    except OSError:
        return ""


def access_token():
    """Docker edition: the token that protects the web UI (env DRIVEPINNER_TOKEN, else generated once, kept 0600)."""
    env = os.environ.get("DRIVEPINNER_TOKEN", "").strip()
    if env:
        return env
    try:
        tok = open(ACCESS_TOKEN_FILE).read().strip()
    except OSError:
        tok = ""
    if not tok:
        tok = secrets.token_urlsafe(24)
        C.write_secret(ACCESS_TOKEN_FILE, tok)
    return tok


def lan_token():
    return access_token() if C.CONTAINER else C.settings().get("lanToken", "")


def lan_on():
    return C.CONTAINER or bool(C.settings()["lanAccess"])
EXT_ID = f"{C.LABEL}.finder"
SERVICE_LABEL = f"{C.LABEL}.service"
# lock and temp files (Office ~$x, LibreOffice .~lock.x#, editors' x.tmp.123.ab12 / .swp, Finder .DS_Store and
# AppleDouble ._x): short-lived or local-only, never worth keeping offline, counting as missing or listing as activity
TEMP_RE = re.compile(r"(^|/)(~\$|\.~lock\.|~WRL|\._)[^/]*$|(^|/)\.DS_Store$|\.(tmp|swp)$|\.tmp\.\d+(\.[0-9a-f]+)?$|"
                     r"(^|/)\.!\d+![^/]*$|\.pyc\.\d+$|"      # sed -i / python writing a file
                     r"(^|/)\.[^/]+\.[^/.]+\.(?-i:(?=[a-z]*[A-Z0-9])[A-Za-z0-9]{6})$", re.I)  # rsync: .name.ext.Xy12Zq
IGNORED_FILE = f"{C.CONF}/ignored.json"   # pin key -> drive-relative paths the user chose to leave out (Offline page)
IGNORED_LOCK = threading.Lock()


def ignored(key=None):
    data = C.read_json(IGNORED_FILE, {})
    return data if key is None else set(data.get(key) or [])


def set_ignored(key, add=(), remove=(), clear=False):
    with IGNORED_LOCK:
        data = C.read_json(IGNORED_FILE, {})
        cur = set() if clear else set(data.get(key) or [])
        cur |= {str(x) for x in add}
        cur -= {str(x) for x in remove}
        if cur:
            data[key] = sorted(cur)[:5000]
        else:
            data.pop(key, None)
        C.write_json(IGNORED_FILE, data)
    return len(cur)

if ISOLATED:  # a test instance must not touch the real ~/DrivePinner folder
    cli.link_unified = lambda: None

# rclone messages that are not a problem for the user: shown muted, the page explains them (hint.<key>)
BENIGN = {
    "failing create to indicate lack of support for 'exclusive' mode": "exclusive",
    "context canceled": "canceled",
    "no VFS found with name": "novfs",
    "Failed to unmount": "unmount",
    "mount not found": "unmount",
    "source file is being updated": "updating",   # changed while uploading: rclone uploads it again once stable
    "is unexpectedly larger than the remote object": "larger",  # cloud still has the empty placeholder: the cached copy is uploaded
    "ObjectHandle is Invalid": "vault",            # OneDrive's Personal Vault is locked for every app but Microsoft's
    "failed to read input JSON": "rcclosed",      # an RC caller (status probe) hung up before sending its request
}
ISSUE_DAYS = 1           # an error that did not come back for a day is over (the daily check touches every offline item)
UPLOAD_STUCK = 3600      # s: an edit that still is not in the cloud after this needs the user
HEAL_TRIES = 3           # failed automatic downloads before a missing file is flagged
MISSING_KEEP = 5000      # missing files remembered per offline item (the page shows them in pages)
MISSING_PAGE = 20
ISSUES_IGNORED_FILE = f"{C.CONF}/issues-ignored.json"   # {"once": {issue key: last seen}, "patterns": [issue key]}
URL_RE = re.compile(r'"?\b(?:https?)://([^/\s"?]+)(/[^\s"?]*)?(\?[^\s"]*)?"?')


# backend message catalogue for the page (it may show another language than the server, e.g. a phone on "auto")
MSGS_JS = json.dumps({k: {"en": en, "tr": tr} for k, (en, tr) in C.MSGS.items()}, ensure_ascii=False).replace("<", "\\u003c")


def run_sync_job(jid, dry):
    """Preview (dry run) or run a sync job now, as a background job shown in Activity and in the Sync jobs card."""
    sj = syncjobs.get(jid)
    j = ops.new_job("sync", syncjobs.label(sj), sync=jid, dry=dry, mode=sj["mode"])

    def run():
        try:
            rec = syncjobs.execute(jid, dry=dry, cancel=lambda: bool(j.get("_cancel")),
                                   progress=lambda p: j.update(progress=p))
        except Exception as e:
            return ops.finish(j, "error", e)
        j["result"] = rec
        if rec.get("msg"):  # skipped (offline) / blocked by the delete guard: the page shows it in its language
            j.update(msg=rec["msg"], params=rec.get("params", {}))
        st = {"done": "done", "canceled": "canceled"}.get(rec["status"], "error")
        ops.finish(j, st, rec.get("error", "") if st == "error" else "")
    threading.Thread(target=run, daemon=True).start()
    return ops.public(j)


def keyed(e):
    """Message key + params of a C.UserError-style exception, for the web UI (its text is already localized)."""
    return {"msg": e.key, "params": e.params} if isinstance(e, C._Keyed) else {}


def short_url(m):
    """'https://www.googleapis.com/upload/drive/v3/files?alt=json&...' -> 'www.googleapis.com/upload/drive/…'"""
    segs = [x for x in (m.group(2) or "").split("/") if x]
    return m.group(1) + ("/" + "/".join(segs[:2]) if segs else "") + ("/…" if len(segs) > 2 or m.group(3) else "")


def readable(msg):
    """rclone error text without full API URLs (query strings, ids): host + short path is enough to read."""
    return re.sub(r"\s{2,}", " ", URL_RE.sub(short_url, msg)).strip()


def issue_key(detail):
    """Issues with the same message apart from numbers (sizes, times, ids) are one issue."""
    return re.sub(r"\d+", "#", detail)[:120]


def tail(path, n=4000):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - n * 200))
            return f.read().decode(errors="replace").splitlines()[-n:]
    except OSError:
        return []


def save_json(path, obj):
    tmp = f"{path}.{threading.get_ident()}.tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f)
    os.replace(tmp, path)


def drive_mode(d):
    return C.state().get(d["id"], {}).get("mode", "stopped")


def online(d):
    return drive_mode(d) == "online"


def under(key, pin):
    """key is pin or inside it ('gdrive:' pins the whole drive)."""
    return key == pin or key.startswith(pin if pin.endswith(":") else pin + "/")


def rel_parent(rel):
    return rel.rsplit("/", 1)[0] if "/" in rel else ""


def walk_size(base, cap=None):
    """(files, bytes) under a local cache path, which may be a single file. Stops counting at cap files."""
    if os.path.isfile(base):
        return 1, os.path.getsize(base)
    files = size = 0
    for root, _, names in os.walk(base):
        for n in names:
            try:
                size += os.path.getsize(os.path.join(root, n)); files += 1
            except OSError:
                pass
            if cap and files >= cap:
                return files, size
    return files, size


def walk_disk(base, cap=20000):
    """Disk bytes of a cached folder (local cache dir, capped so huge folders stay fast)."""
    total = n = 0
    for root, _, names in os.walk(base):
        for nm in names:
            total += C.disk_usage(os.path.join(root, nm)); n += 1
            if n >= cap:
                return total
    return total


def mounts_table():
    """mount point -> 'FUSE-T' | 'NFS' | 'offline' from mount(8) (never stats a mount, so it cannot hang)."""
    out = {}
    if not C.MAC:  # Linux: /proc/self/mountinfo; the cloud mount's source is the remote, the offline view's a path
        for mp, fstype, src, _ in C.linux_mounts():
            if fstype.startswith("fuse"):
                out[mp] = "offline" if src.startswith("/") else "FUSE"
        return out
    for l in subprocess.run(["mount"], capture_output=True, text=True).stdout.splitlines():
        m = re.match(r"^(.*?) on (.*?) \((.*)\)$", l)
        if m:
            src, mp, opts = m.groups()
            # NFS backend, SMB backend (Bonjour name before 0.9.12, 127.0.0.1:<port> since: DP-69)
            fuse_t = src.startswith(("fuse-t:", "DrivePinner:")) or "._smb._tcp." in src or src.startswith("//Guest:@127.0.0.1:")
            out[mp] = "FUSE-T" if fuse_t else ("NFS" if "nfs" in opts else opts.split(",")[0])
    return out


# ---------------------------------------------------------------- drive <-> rclone fs strings
def _norm_fs(fs):
    fs = str(fs or "").rstrip("/")
    return re.sub(r"\{[^}]*\}:", ":", fs)  # 'gdrive{a1b2}:x' (fs with overrides) -> 'gdrive:x'


def drive_of_fs(fs):
    f = _norm_fs(fs)
    if not f:
        return None
    for d in C.drives(False):
        r = d["remote"].rstrip("/")
        if f == r:
            return d
        if f.startswith(C.cache_dir(d)):
            return d
    return None


def transfer_drive(t):
    """(drive id, 'up'|'down') of an rclone transfer: uploads go cache -> remote, downloads remote -> cache."""
    dst, src = drive_of_fs(t.get("dstFs")), drive_of_fs(t.get("srcFs"))
    if dst and not str(t.get("dstFs", "")).startswith("/"):
        return dst["id"], "up"
    if src:
        return src["id"], "down"
    ds = C.drives()
    return (ds[0]["id"] if len(ds) == 1 else ""), "down"


# ---------------------------------------------------------------- background: what each pinned item really has
# Remote facts come from the provider API through RC, local facts from rclone's cache records, so a file whose
# cache holds an older/empty version counts as missing, not as offline.
SCANS_FILE = f"{WEB_CACHE}/scans.json"   # kept across restarts: an offline drive cannot be rescanned
SCANS, SCANS_LOCK, SCAN_NOW = C.read_json(SCANS_FILE, {}), threading.Lock(), threading.Event()


def scan_pin(key):
    d, rel = C.split_key(key)
    if d is None:
        return {"exists": False, "isDir": True, "files": None, "bytes": None}
    st = {"IsDir": True} if not rel else C.rc("operations/stat", timeout=60, fs=d["remote"], remote=rel).get("item")
    if not st:
        return {"exists": False, "isDir": True, "files": None, "bytes": None}
    items = C.rc("operations/list", timeout=900, fs=d["remote"], remote=rel,
                 opt={"recurse": True, "filesOnly": True, "noMimeType": True}).get("list", []) if st.get("IsDir") else [st]
    info = {"exists": True, "isDir": bool(st.get("IsDir")), "files": 0, "bytes": 0, "okFiles": 0, "okBytes": 0,
            "disk": 0, "missingCount": 0, "missing": [], "scannedAt": int(time.time())}
    skip = ignored(key)
    pins, ex = C.lines(C.PINS), C.lines(C.EXCLUDES)
    mounted = C.state().get(d["id"], {}).get("mode") == "online"
    info["hidden"], info["hiddenCount"] = [], 0
    sizes = {}
    for it in items:
        sizes.setdefault(it["Path"], []).append(it.get("Size", 0))
    for it in items:
        if it.get("IsDir") or TEMP_RE.search(it["Path"]) or ex and not C.offline(C.key_of(d, it["Path"]), pins, ex):
            continue  # folder / temp file / made online-only inside this offline item
        size, twins = it.get("Size", 0), sizes.pop(it["Path"], None)
        if twins is None:
            continue  # Google Drive: another file with the same name in the same folder, counted with the first one
        if len(twins) > 1:  # the mount shows one of them: that one counts, the others are unreachable
            try:
                size = os.lstat(os.path.join(C.mount_path(d), it["Path"])).st_size if mounted else size
            except OSError:
                pass
            info["hiddenCount"] += len(twins) - 1
            info["hidden"] = (info["hidden"] + [it["Path"]])[:500]
        state, disk = C.local_state(d, it["Path"], size)
        info["files"] += 1; info["bytes"] += max(0, size); info["disk"] += disk
        if state == "ok":
            info["okFiles"] += 1; info["okBytes"] += max(0, size)
        elif it["Path"] in skip:
            continue  # ignored by the user: neither missing nor offline
        elif mounted and not os.path.lexists(os.path.join(C.mount_path(d), it["Path"])):
            # the provider lists it but the mount cannot show it: on Google Drive, two folders with the same name
            # in one place show as one, the other's files are unreachable and can never be made offline
            info["files"] -= 1; info["bytes"] -= max(0, size); info["hiddenCount"] += 1
            if len(info["hidden"]) < 500:
                info["hidden"].append(it["Path"])
        else:
            info["missingCount"] += 1
            if len(info["missing"]) < MISSING_KEEP:
                info["missing"].append({"path": it["Path"], "size": size, "state": state,
                                        **({"twin": True} if len(twins) > 1 else {})})
    return info


def still_missing(d, m, tries=None):
    """The current record of a missing file, or None when it is local by now or gone. A listing of a big folder takes
    minutes: a file edited on this Mac meanwhile differs from its listed size although the local copy is the newest."""
    p = os.path.join(C.mount_path(d), m["path"])
    try:
        size = os.lstat(p).st_size
    except FileNotFoundError:
        return None
    except OSError:
        return m
    if m["state"] == "stale" and not m.get("twin"):
        try:  # only the provider knows whether the mount's view is the old one
            it = C.rc("operations/stat", timeout=60, fs=d["remote"], remote=m["path"]).get("item")
        except Exception:
            return m
        if not it:
            return None
        size = it.get("Size", size)
    elif m["size"] < 0:
        size = m["size"]  # Google Docs have no size
    state, _ = C.local_state(d, m["path"], size)
    return None if state == "ok" else {**m, "size": size, "state": state}


def settle(d, info, paths=None):
    """Look again at the missing files of a scan (all, or only `paths`) and update its counts."""
    try:
        if not os.listdir(C.mount_path(d)):
            return info  # mount gone (empty mount point): nothing can be said about the files
    except OSError:
        return info
    todo = [m for m in info.get("missing", []) if paths is None or m["path"] in paths]
    with ThreadPoolExecutor(6) as pool:
        now = dict(zip((m["path"] for m in todo), pool.map(lambda m: still_missing(d, m), todo)))
    keep = []
    for m in info.get("missing", []):
        if m["path"] not in now:
            keep.append(m); continue
        cur = now[m["path"]]
        if cur:
            keep.append(cur); continue
        info["missingCount"] -= 1
        if os.path.lexists(os.path.join(C.mount_path(d), m["path"])):
            info["okFiles"] += 1; info["okBytes"] += max(0, m["size"])
        else:
            info["files"] -= 1; info["bytes"] -= max(0, m["size"])
        HEAL.pop(C.key_of(d, m["path"]), None)
    info["missing"] = keep
    return info


def recent_file_errors():
    """path inside a drive -> last rclone error about it (shown next to a missing file)."""
    out = {}
    for l in tail(LOGS["rclone"], 5000):
        m = re.match(r"^\S+ \S+ ERROR\s*:\s*(.+?): (.*)$", l)
        if m and not any(b in l for b in BENIGN):
            out[m.group(1)] = SECRET_RE.sub(r"\1=***", m.group(2))[:300]
    return out


def store_scan(key, info):
    pins = C.lines(C.PINS)
    if key not in pins:
        return  # removed from the list meanwhile
    with SCANS_LOCK:
        SCANS[key] = info
        for k in [k for k in SCANS if k not in pins]:
            del SCANS[k]
        snapshot = dict(SCANS)
    save_json(SCANS_FILE, snapshot)


def scan_worker():
    quick = 0
    while True:
        partial = False
        for key in C.lines(C.PINS):
            d, _ = C.split_key(key)
            if d is None or not online(d):
                continue  # offline drive: keep the last facts, never ask a provider we cannot reach
            with SCANS_LOCK:
                prev = copy.deepcopy(SCANS.get(key) or {})
            try:
                # big trees (200k+ files) cost thousands of API calls: rescan them every 6 h, in between only look
                # again at the files that were missing
                if (prev.get("files") or 0) > 20000 and time.time() - prev.get("scannedAt", 0) < 6 * 3600:
                    if not prev.get("missing"):
                        continue
                    info = prev
                else:
                    info = scan_pin(key)
                if info.get("missing"):
                    settle(d, info)
                store_scan(key, info)
                heal(d, key, info)
            except Exception as e:
                if not isinstance(e, (OSError, ValueError)):
                    C.log(f"offline check of {key}: {type(e).__name__}: {e}")
                continue  # RC busy/restarting: keep previous facts
            partial |= any(m.get("state") == "partial" for m in info.get("missing", []))
        # a download that just finished can still look partial: the reader's close reaches rclone after `cat`
        # returns (FUSE release is asynchronous) and rclone writes the cache record then; look again shortly
        quick = quick + 1 if partial and quick < 3 else 0
        SCAN_NOW.wait(10 if quick else 300); SCAN_NOW.clear()


HEAL = {}   # file key -> [failed automatic downloads in a row, time of the next try]


def read_through(d, rel):
    """Read a file through the mount: rclone downloads what is missing into its cache. '' or the error."""
    try:
        with open(os.path.join(C.mount_path(d), rel), "rb") as f:
            while f.read(8 << 20):
                pass
        return ""
    except OSError as e:
        return e.strerror or str(e)


def heal(d, key, info, budget=300):
    """Download the missing files of an offline item (new or changed in the cloud, or evicted). A file that fails is
    tried again after 5, 10, 20... minutes (at most 6 h); the page flags it after HEAL_TRIES failures."""
    end = time.time() + budget  # a big backlog continues in the next pass, so other items are looked at too
    due = [m for m in info.get("missing", []) if HEAL.get(C.key_of(d, m["path"]), (0, 0))[1] <= time.time()]
    for i in range(0, len(due), 100):
        if (time.time() > end or not online(d) or C.settings()["transfersPaused"]
                or key in C.lines(C.ACTIVE) or key in C.lines(C.PENDING)):
            return
        part = due[i:i + 100]
        # an older version: the mount may not know about the new one yet, re-read those folders first
        for folder in {rel_parent(m["path"]) for m in part if m["state"] == "stale"}:
            try:
                C.rc("vfs/refresh", timeout=60, fs=d["remote"], recursive="false", **({"dir": folder} if folder else {}))
            except Exception:
                pass
        with ThreadPoolExecutor(C.settings()["parallelDownloads"]) as pool:
            res = dict(zip((m["path"] for m in part), pool.map(lambda m: read_through(d, m["path"]), part)))
        time.sleep(1)  # rclone writes the cache record just after the last close
        settle(d, info, set(res))
        if online(d):  # a connection that dropped meanwhile is not the files' fault
            errs = recent_file_errors()
            for m in info["missing"]:
                if m["path"] in res:
                    k = C.key_of(d, m["path"])
                    n = HEAL.get(k, (0, 0))[0] + 1
                    HEAL[k] = (n, time.time() + min(6 * 3600, 300 * 2 ** (n - 1)))
                    m["tries"], m["error"] = n, res[m["path"]] or errs.get(m["path"], "")
        store_scan(key, info)


def shown_missing(scan, ign):
    """Missing files for the page, the ones that keep failing first."""
    miss = [m for m in scan.get("missing", []) if m["path"] not in ign and not TEMP_RE.search(m["path"])]
    return sorted(miss, key=lambda m: -(m.get("tries", 0) >= HEAL_TRIES))


def missing_page(key, page):
    with SCANS_LOCK:
        miss = shown_missing(SCANS.get(key) or {}, ignored(key))
    last = max(0, (len(miss) - 1) // MISSING_PAGE)
    page = max(0, min(page, last))
    return {"items": miss[page * MISSING_PAGE:(page + 1) * MISSING_PAGE], "page": page, "pages": last + 1}


def pin_info(key, active, pending=()):
    d, rel = C.split_key(key)
    with SCANS_LOCK:
        t = SCANS.get(key)
    p = {"key": key, "drive": d["id"] if d else key.split(":")[0], "path": rel if d else key.partition(":")[2],
         "active": key in active, "queued": key in pending and key not in active, "exists": d is not None,
         "isDir": True, "totalFiles": None, "totalBytes": None, "cachedFiles": 0, "cachedBytes": 0, "diskBytes": 0,
         "missingCount": 0, "stuckCount": 0, "missing": [], "scannedAt": None, "hiddenCount": 0, "hidden": []}
    ign = ignored(key)
    p["ignored"], p["ignoredCount"] = sorted(ign)[:200], len(ign)
    if t:
        # ignored after the last scan: leave them out now (the next scan does not count them at all)
        miss = shown_missing(t, ign)
        gone = len(t.get("missing", [])) - len(miss)
        p.update(exists=t["exists"], isDir=t["isDir"], totalFiles=t["files"], totalBytes=t["bytes"],
                 cachedFiles=t.get("okFiles", 0), cachedBytes=t.get("okBytes", 0), diskBytes=t.get("disk", 0),
                 missingCount=max(0, t.get("missingCount", 0) - gone), missing=miss[:MISSING_PAGE],
                 stuckCount=sum(m.get("tries", 0) >= HEAL_TRIES for m in miss), scannedAt=t.get("scannedAt"),
                 hiddenCount=t.get("hiddenCount", 0), hidden=t.get("hidden", [])[:50])
    if p["active"] and d:  # live progress while downloading: count cache files (local disk, cheap)
        c = os.path.join(C.cache_dir(d), rel)
        p["cachedFiles"], p["diskBytes"] = walk_size(c) if os.path.exists(c) else (0, 0)
    return p


def excludes_info():
    """Online-only exceptions inside offline folders, with the offline folder that holds each."""
    pins = C.lines(C.PINS)
    out = []
    for key in C.lines(C.EXCLUDES):
        did, _, rel = key.partition(":")
        parent = max((p for p in pins if key != p and C.under(key, p)), key=len, default="")
        out.append({"key": key, "drive": did, "path": rel, "parent": parent})
    return out


def drop_cached(d, paths):
    """Delete the cached copy (data + record) of files whose cache holds a wrong version. Never a Dirty file
    (an edit not uploaded yet). rclone keeps cache records in memory: a service restart makes it forget them."""
    removed = 0
    for rel in paths:
        rel = C.clean_rel(rel)
        if not rel:
            continue
        meta, data = os.path.join(C.meta_dir(d), rel), os.path.join(C.cache_dir(d), rel)
        try:
            with open(meta) as f:
                if json.load(f).get("Dirty"):
                    continue  # never drop an edit that is not uploaded yet
        except (OSError, ValueError):
            continue
        for f in (meta, data):
            try:
                os.remove(f)
            except OSError:
                pass
        removed += 1
    if removed and restart_service():
        for _ in range(30):
            time.sleep(2)
            if online(d):
                break
    return removed


def missing_of(key):
    with SCANS_LOCK:
        return {m["path"]: m for m in (SCANS.get(key) or {}).get("missing", [])}


def retry_pin(key):
    """Retry: drop cache records holding a wrong version, then download the pin again."""
    d, _ = C.split_key(key)
    if d is None:
        return 0
    miss = missing_of(key)
    for p in miss:
        HEAL.pop(C.key_of(d, p), None)
    removed = drop_cached(d, [p for p, m in miss.items() if m["state"] == "stale"])
    C.add_line(C.PINS, key); C.add_line(C.PENDING, key)
    enqueue("pin", key)
    return removed


def redownload(key, paths, drop=False):
    """Download single missing files of a pin again (drop=True: only remove the wrong cached copy and let the
    next pass download it). Stale copies are dropped first; Dirty files are never touched."""
    d, _ = C.split_key(key)
    miss = missing_of(key)
    paths = [p for p in paths if p in miss]
    if d is None or not paths:
        return 0
    for p in paths:
        HEAL.pop(C.key_of(d, p), None)
    drop_cached(d, [p for p in paths if miss[p]["state"] in (("stale", "partial") if drop else ("stale",))])
    if not drop and online(d):
        for p in paths:
            read_through(d, p)
    SCAN_NOW.set()
    return len(paths)


def enqueue(op, key):
    tmp = os.path.join(C.QUEUE, f".{uuid.uuid4()}.tmp")
    with open(tmp, "w") as f:
        f.write(f"{op}\n{key}\n")
    os.rename(tmp, os.path.join(C.QUEUE, f"{uuid.uuid4()}.req"))


def restart_service():
    if ISOLATED:  # a test instance has no launchd job of its own: never kick the real service
        return False
    return svccontrol.restart_service()


def group(items):
    """Collapse transfers by drive + parent folder."""
    out = OrderedDict()
    for it in items:
        folder = os.path.dirname(it["name"])
        g = out.setdefault((it.get("drive", ""), folder), {"drive": it.get("drive", ""), "folder": folder, "count": 0,
                                                            "bytes": 0, "size": 0, "items": []})
        g["count"] += 1
        g["bytes"] += it.get("bytes", it.get("size", 0)) or 0
        g["size"] += it.get("size", 0) or 0
        if len(g["items"]) < 5:
            g["items"].append(it)
    return list(out.values())


def item_key(item, ds):
    """rclone log item ('Folder/file.txt', relative to a remote) -> {"key", "isDir"} of the drive whose local cache
    knows it (local disk only), the only drive if there is one, else None (the page offers a search instead)."""
    rel = C.clean_rel(item)
    if not rel or rel.startswith("vfs") or " " in item[:1]:
        return None
    for d in ds:
        for base in (C.cache_dir(d), C.meta_dir(d)):
            p = os.path.join(base, rel)
            if os.path.lexists(p):
                return {"key": C.key_of(d, rel), "isDir": os.path.isdir(p)}
    return {"key": C.key_of(ds[0], rel), "isDir": False} if len(ds) == 1 else None


def resolved_by(e, now):
    """Why an issue is over ('expired' | 'uploaded' | 'downloaded'), or '' while it is not. e["all"]: its files -> first time."""
    if e["last"] and e["last"] < datetime.fromtimestamp(now - ISSUE_DAYS * 86400).strftime("%Y-%m-%d %H:%M:%S"):
        return "expired"
    m = re.match(r"download failed under (.+)$", e["message"])
    if m:
        with SCANS_LOCK:
            s = SCANS.get(m.group(1)) or {}
        fresh = e["last"] < datetime.fromtimestamp(s.get("scannedAt") or 0).strftime("%Y-%m-%d %H:%M:%S")
        return "downloaded" if m.group(1) not in C.lines(C.PINS) or fresh and not s.get("missingCount") else ""
    if e["message"].startswith("Failed to copy") and e["all"] and not any(waiting_upload(i) for i in e["all"]):
        return "uploaded"
    return ""


def waiting_upload(item):
    """Does any drive's cache hold an edit of this file that is not in the cloud yet?"""
    rel = C.clean_rel(item)
    for d in C.drives(False) if rel else ():
        try:
            with open(os.path.join(C.meta_dir(d), rel)) as f:
                if json.load(f).get("Dirty"):
                    return True
        except (OSError, ValueError):
            pass
    return False


def issue_level(e, now):
    """critical: the user has to act (sign in again, free space, an edit that does not reach the cloud);
    warning: DrivePinner keeps trying by itself."""
    if C.error_kind(e["message"]) in ("auth", "storageFull") or "prune aborted" in e["message"]:
        return "critical"
    hour_ago = datetime.fromtimestamp(now - UPLOAD_STUCK).strftime("%Y-%m-%d %H:%M:%S")
    return "critical" if any(t and t < hour_ago and waiting_upload(i) for i, t in e["all"].items()) else "warning"


def errors():
    cleared = C.settings()["errorsClearedAt"]
    agg = OrderedDict()
    for src, path in LOGS.items():
        for l in tail(path, 3000):
            if not ERR_RE.search(l) or re.search(r"(^|/)(~\$|\.~lock\.)", l):
                continue
            l = SECRET_RE.sub(r"\1=***", l)
            m = re.match(r"^(\d{4}[/-]\d\d[/-]\d\d \d\d:\d\d:\d\d)\s+(?:ERROR|CRITICAL)?\s*:?\s*(.*)$", l)
            when, msg = (m.group(1).replace("/", "-"), m.group(2)) if m else ("", l)
            if cleared and when and when <= cleared:
                continue
            msg = readable(msg)
            item, _, detail = msg.partition(": ") if ": " in msg and not msg.startswith("nfs:") else ("", "", msg)
            key = issue_key(detail or msg)
            e = agg.setdefault(key, {"source": src, "message": detail or msg, "count": 0, "items": [], "last": "",
                                      "all": {}})
            e["count"] += 1
            if item and len(e["all"]) < 200:
                e["all"].setdefault(item, when)
            e["last"] = when
            if item and item not in e["items"] and len(e["items"]) < 3:
                e["items"].append(item)
    out, ds, now, alert_on = [], C.drives(), time.time(), C.settings()["alertLevel"]
    ign = C.read_json(ISSUES_IGNORED_FILE, {})
    once, pats = ign.get("once") or {}, set(ign.get("patterns") or [])
    for k, e in agg.items():
        hint = next((h for b, h in BENIGN.items() if b in e["message"]), None) or resolved_by(e, now) or None
        # "Ignore": hidden until it happens again; "Ignore similar": this kind of message is always set aside
        ignored = "similar" if k in pats else "once" if once.get(k) and e["last"] <= once[k] else ""
        level = "info" if hint else issue_level(e, now)
        e.pop("all")
        # alert: colours the menu bar icon, counts in the sidebar and sends a notification
        alert = not ignored and (level == "critical" or level == alert_on)
        out.append({**e, "id": k, "benign": bool(hint), "hint": hint, "ignored": ignored, "level": level, "alert": alert,
                    "keys": [item_key(i, ds) for i in e["items"]]})
    return sorted(out, key=lambda e: e["last"], reverse=True)[:40]


# ---------------------------------------------------------------- quota (operations/about per drive)
ABOUT = C.read_json(ABOUT_FILE, {})


def about_worker():
    while True:
        changed = False
        for d in C.drives():
            if not online(d) or time.time() - ABOUT.get(d["id"], {}).get("at", 0) < 600:
                continue
            try:
                a = C.rc("operations/about", timeout=30, fs=d["remote"])
            except Exception:
                continue
            ABOUT[d["id"]] = {k: a.get(k) for k in ("total", "used", "free", "trashed", "other")} | {"at": int(time.time())}
            changed = True
        if changed:
            save_json(ABOUT_FILE, ABOUT)
        time.sleep(15)


# ---------------------------------------------------------------- versions (Settings > About, sidebar)
def versions():
    if getattr(versions, "cache", None):
        return versions.cache
    run = lambda *a: subprocess.run(list(a), capture_output=True, text=True, timeout=15).stdout
    try:
        dp = open(VERSION_FILE).read().strip()
    except OSError:
        dp = ""
    m = re.search(r"rclone (v[\w.\-]+)", run(C.rclone_bin(), "version"))
    if not C.MAC:  # Linux: libfuse3 (fusermount3 -V) and the distribution (os-release)
        try:
            fv = re.search(r"version:\s*([\d.]+)", subprocess.run(["fusermount3", "-V"], capture_output=True, text=True, timeout=5).stdout)
        except OSError:
            fv = None
        osr = dict(re.findall(r'^(\w+)="?([^"\n]*)"?$', open("/etc/os-release").read(), re.M)) if os.path.exists("/etc/os-release") else {}
        versions.cache = {"drivepinner": dp, "rclone": m.group(1) if m else "", "fuse": fv.group(1) if fv else "",
                          "os": f"{osr.get('PRETTY_NAME', platform.system())} · {platform.machine()} · kernel {platform.release()}"
                                + (" · Docker" if C.CONTAINER else ""),
                          "python": platform.python_version()}
        return versions.cache
    fuse = ""
    pkg = next((l for l in run("pkgutil", "--pkgs").split() if l.startswith("org.fuse-t.core")), "")
    if pkg:
        fuse = (re.search(r"version: (\S+)", run("pkgutil", "--pkg-info", pkg)) or re.search(r"(\d[\d.]+)$", pkg) or [None, ""])[1]
    if not fuse:  # no installer receipt: the library file carries the version (libfuse-t-1.2.9.dylib)
        libs = [f for f in (os.listdir("/usr/local/lib") if os.path.isdir("/usr/local/lib") else []) if re.match(r"libfuse-t-[\d.]+\.dylib$", f)]
        fuse = re.search(r"([\d.]+)\.dylib", sorted(libs)[-1]).group(1) if libs else ""
    mac = run("sw_vers", "-productVersion").strip()
    versions.cache = {"drivepinner": dp, "rclone": m.group(1) if m else "", "fuset": fuse,
                      "macos": f"{mac} ({run('sw_vers', '-buildVersion').strip()})" if mac else platform.mac_ver()[0],
                      "python": platform.python_version()}
    return versions.cache


# ---------------------------------------------------------------- status poller; the page reads the latest snapshot
SNAP = {"status": None}
SPEED = deque(maxlen=150)   # (time, bytes/s) for the activity chart
LAST_VFS = {}               # drive id -> last vfs/stats + queue (shown, marked stale, while a drive is offline)


def drive_record(d, st, mt):
    s = st.get(d["id"], {})
    mode = s.get("mode", "stopped") if d.get("enabled", True) else "disabled"
    p = C.provider(d)
    rec = {"id": d["id"], "name": d["name"], "remote": d["remote"], "provider": d.get("provider", ""),
           "providerName": p["name"], "color": p["color"], "mount": d["mount"], "enabled": d.get("enabled", True),
           "onlineOnly": bool(d.get("onlineOnly")), "mode": mode, "error": s.get("error", ""), "since": s.get("since"),
           "errorKind": C.error_kind(s.get("error", "")), "retryAt": s.get("retryAt"), "tries": s.get("tries"),
           "offlineFiles": s.get("files"), "mountType": mt.get(os.path.realpath(C.mount_path(d)), ""),
           "quota": ABOUT.get(d["id"])}
    if mode == "offline":
        rec["mountType"] = "offline"
    if mode == "online":
        try:
            vs = C.rc("vfs/stats", timeout=5, fs=d["remote"])
            q = C.rc("vfs/queue", timeout=5, fs=d["remote"]).get("queue", [])
            LAST_VFS[d["id"]] = {"cache": vs.get("diskCache", {}), "vfsOpt": vs.get("opt", {}),
                                 "uploads": [{"name": u["name"], "size": u.get("size", 0), "uploading": u.get("uploading", False),
                                              "tries": u.get("tries", 0)} for u in q], "at": int(time.time())}
            rec["live"] = True
        except Exception as e:
            rec["vfsError"] = str(e)[:200]
    rec.update(LAST_VFS.get(d["id"], {"cache": {}, "vfsOpt": {}, "uploads": []}))
    if not rec.get("live"):
        rec["uploads"] = []  # an offline drive uploads nothing; its dirty files wait in the cache
    return rec


def collect():
    out = {"time": time.strftime("%H:%M:%S"), "rcOk": True}
    st, mt = C.state(), mounts_table()
    out["serviceRunning"] = bool(st.get("_service")) and time.time() - st["_service"].get("at", 0) < 120
    out["serviceStopped"] = svccontrol.wanted() == svccontrol.STOPPED
    try:
        s = C.rc("core/stats", timeout=5)
        out["version"] = C.rc("core/version", timeout=5).get("version", "")
        done = C.rc("core/transferred", timeout=5).get("transferred", [])
    except Exception as e:
        out.update(rcOk=False, rcError=str(e)[:200]); s, done = {}, []
    out["speed"] = s.get("speed", 0)
    out["totals"] = {k: s.get(k, 0) for k in ("bytes", "transfers", "errors", "checks", "elapsedTime")}
    xfer = []
    for t in s.get("transferring") or []:
        did, _ = transfer_drive(t)
        xfer.append({"name": t["name"], "drive": did, "size": t.get("size", 0), "bytes": t.get("bytes", 0),
                     "percentage": t.get("percentage", 0), "speed": t.get("speed", 0)})
    out["transferring"] = group(xfer)
    out["transferCount"] = len(xfer)
    record_history(done)
    comp = []
    for t in done[-300:]:
        if empty_read(t):
            continue
        did, direction = transfer_drive(t)
        comp.append({"name": t["name"], "drive": did, "size": moved_bytes(t), "error": t.get("error", ""),
                     "at": (t.get("completed_at") or "")[11:19], "upload": direction == "up"})
    out["completed"] = group(comp[::-1])[:20]
    out["drives"] = [drive_record(d, st, mt) for d in C.drives(False)]
    out["uploads"] = [dict(u, drive=r["id"]) for r in out["drives"] for u in r["uploads"]]
    return out


def refresh_snapshot():
    """After an ignore/un-ignore: the page's next status read shows it (the poller refreshes every few seconds)."""
    snap = SNAP["status"]
    if snap:
        active, pending = set(C.lines(C.ACTIVE)), C.lines(C.PENDING)
        SNAP["status"] = dict(snap, errors=errors(), pins=[pin_info(p, active, pending) for p in C.lines(C.PINS)],
                              excludes=excludes_info())


def poller():
    prev_active, prev_pins, prev_pending = set(), set(), set()
    while True:
        try:
            snap = collect()
        except Exception as e:
            snap = dict(SNAP["status"] or {"transferring": [], "uploads": [], "completed": [], "drives": []})
            snap.update(time=time.strftime("%H:%M:%S"), rcOk=False, rcError=str(e)[:200])
        active, pending = set(C.lines(C.ACTIVE)), C.lines(C.PENDING)
        pins = set(C.lines(C.PINS))
        if (prev_active - active) or (pins - prev_pins) or (prev_pending - set(pending)):
            SCAN_NOW.set()  # a download finished or a pin was added: recount it now, not in 5 minutes
        prev_active, prev_pins, prev_pending = active, pins, set(pending)
        snap["pins"] = [pin_info(p, active, pending) for p in C.lines(C.PINS)]
        snap["queuedPins"] = [p for p in pending if p not in active]
        snap["excludes"] = excludes_info()
        snap["pendingRequests"] = len([f for f in os.listdir(C.QUEUE) if f.endswith(".req")])
        snap["errors"] = errors()
        if C.MAC:
            snap["extensionRunning"] = subprocess.run(["pgrep", "-f", "DrivePinnerFinder.appex"], capture_output=True).returncode == 0
            snap["menubarRunning"] = subprocess.run(["pgrep", "-f", "DrivePinner.app/Contents/MacOS"], capture_output=True).returncode == 0
        snap["platform"] = C.PLATFORM
        s = C.settings()
        s.pop("lanToken", None)
        snap["settings"] = s
        snap["paths"] = {"cache": C.RCLONE_CACHE.replace(C.HOME, "~"), "config": C.CONF.replace(C.HOME, "~"),
                         "logs": C.LOGDIR.replace(C.HOME, "~")}
        snap["lan"] = lan_status()
        snap["versions"] = versions()
        snap["jobs"] = [{k: v for k, v in j.items() if k not in ("result", "items")} | {"items": (j.get("items") or [])[:5]}
                        for j in ops.jobs()[:15]]
        SPEED.append((int(time.time()), snap.get("speed", 0) if snap.get("rcOk") else 0))
        snap["speedHistory"] = list(SPEED)
        SNAP["status"] = snap
        time.sleep(2)


# ---------------------------------------------------------------- transfer history
HIST_LOCK, HIST_SEEN = threading.Lock(), set()


def _load_hist_seen():
    for l in tail(C.HISTORY, 3000):
        try:
            e = json.loads(l); HIST_SEEN.add(f"{e.get('drive', '')}|{e['name']}|{e['t']}")
        except (ValueError, KeyError):
            pass


def choice_of(body):
    """The user's choices sent with an organize request, as plain strings (organize.chosen_form checks them)."""
    strs = lambda v: {str(k): str(x) for k, x in v.items()} if isinstance(v, dict) else {}
    skip = body.get("skip")
    return {"keep": strs(body.get("keep")), "dest": strs(body.get("dest")), "dup": "move" if body.get("dup") == "move" else "delete",
            "skip": [str(k) for k in skip][:20000] if isinstance(skip, list) else []}


def parse_ts(s):
    try:  # "2026-12-03T10:43:46.459079+03:00" -> epoch seconds
        return datetime.fromisoformat(s).timestamp()
    except (ValueError, TypeError):
        return time.time()


def moved_bytes(t):
    """Bytes a finished rclone transfer really moved. rclone reports a read of a few KB inside a 15 GB zip as a transfer
    of a 15 GB file. Only reads through a mount (no destination) can be partial; server-side moves report 0. DP-74"""
    full = t.get("size", 0) or 0
    return full if t.get("dstFs") or t.get("bytes") is None else t["bytes"]


def empty_read(t):
    """A file opened and closed (or continued by another reader) before any data came: not a download."""
    return not t.get("error") and (t.get("size") or 0) > 0 and moved_bytes(t) == 0


def history_row(t, ts, did, direction):
    """One finished rclone transfer as a history row: "size" = bytes transferred, "full" = file size if only a part came."""
    full, got = t.get("size", 0) or 0, moved_bytes(t)
    return {"t": ts, "drive": did, "name": t["name"], "size": got, "dir": direction, "error": t.get("error", ""),
            **({"full": full} if got < full else {})}


def record_history(done):
    new = []
    with HIST_LOCK:
        for t in done:
            ts = round(parse_ts(t.get("completed_at") or t.get("started_at") or ""), 3)
            did, direction = transfer_drive(t)
            k = f"{did}|{t['name']}|{ts}"
            if k in HIST_SEEN or TEMP_RE.search(t["name"]) or empty_read(t):
                continue
            HIST_SEEN.add(k)
            new.append(history_row(t, ts, did, direction))
        if new:
            with open(C.HISTORY, "a") as f:
                f.writelines(json.dumps(r) + "\n" for r in new)


def read_history():
    # shortcut: reads the whole file per request; rotate/aggregate when it passes ~100 MB
    out = []
    try:
        for l in open(C.HISTORY):
            try:
                r = json.loads(l); r.setdefault("drive", ""); out.append(r)
            except ValueError:
                pass
    except OSError:
        pass
    return out


def forget_drive(did):
    """Remove a drive and everything DrivePinner remembers about it (history, ignored files, caches, stats)."""
    mine = lambda k: k == did or str(k).startswith(did + ":")
    for lock, cache in ((SCANS_LOCK, SCANS), (DIRSIZE_LOCK, DIRSIZES), (BROWSE_LOCK, BROWSE_CACHE), (None, ABOUT)):
        if lock:
            lock.acquire()
        try:
            for k in [k for k in cache if mine(k)]:
                cache.pop(k, None)
        finally:
            if lock:
                lock.release()
    ops.INDEX.pop(did, None)
    with HIST_LOCK:
        cli.remove_drive(did)            # drives.json, pins, then the files (cli.purge_drive_data)
        for k in [k for k in HIST_SEEN if k.startswith(did + "|")]:
            HIST_SEEN.discard(k)
    STATS.pop(did, None)
    STATS_NOW.set()
    refresh_snapshot()


def history_query(q):
    g = lambda k, d="": (q.get(k, [d])[0] or d)
    lo, hi = float(g("from", "0")), float(g("to", "0")) or time.time() + 60
    text, direction, drv = g("q").lower(), g("dir"), g("drive")
    errors_only = g("errors") == "1"
    ids = {d["id"] for d in C.drives(False)}   # only drives that exist (a removed drive's rows are purged anyway)
    rows = [r for r in read_history() if r["drive"] in ids and lo <= r["t"] <= hi and (not direction or r["dir"] == direction)
            and (not drv or r["drive"] == drv) and (not text or text in r["name"].lower()) and (not errors_only or r.get("error"))]
    summary = {"count": len(rows), "up": sum(r["size"] for r in rows if r["dir"] == "up"),
               "down": sum(r["size"] for r in rows if r["dir"] == "down"),
               "upCount": sum(r["dir"] == "up" for r in rows), "errors": sum(bool(r.get("error")) for r in rows)}
    rows.sort(key=lambda r: r["t"], reverse=True)
    return {"summary": summary, "rows": rows[:max(1, min(5000, int(g("limit", "500"))))]}


# ---------------------------------------------------------------- statistics (background; "" = all drives)
STATS, STATS_NOW = {}, threading.Event()


def _count_names(hist, direction):
    """(drive, name) -> [times, bytes transferred]"""
    c = {}
    for r in hist:
        if r["dir"] == direction:
            e = c.setdefault((r["drive"], r["name"]), [0, 0])
            e[0] += 1; e[1] += r["size"]
    return c


def compute_stats(hist, caches, drive_ids):
    days = {}
    for r in hist:
        d = time.strftime("%Y-%m-%d", time.localtime(r["t"]))
        e = days.setdefault(d, {"day": d, "up": 0, "down": 0, "upCount": 0, "downCount": 0, "errors": 0})
        e[r["dir"]] += r["size"]; e[r["dir"] + "Count"] += 1; e["errors"] += bool(r.get("error"))
    dl = sorted(days.values(), key=lambda e: e["day"])
    folders = {}
    for r in hist:
        f = "/".join(r["name"].split("/")[:2]) if "/" in r["name"] else ""
        e = folders.setdefault((r["drive"], f), {"drive": r["drive"], "folder": f, "bytes": 0, "count": 0})
        e["bytes"] += r["size"]; e["count"] += 1
    big, per_top, n = [], {}, 0
    for did in drive_ids:
        c = caches.get(did, {"big": [], "top": {}, "n": 0})
        big += [(sz, did, rel) for sz, rel in c["big"]]
        for k, v in c["top"].items():
            per_top[(did, k)] = per_top.get((did, k), 0) + v
        n += c["n"]
    big = sorted(big, reverse=True)[:15]
    pick = lambda key: max(dl, key=lambda e: e[key]) if dl else None
    return {
        "computedAt": int(time.time()), "days": dl[-90:],
        "topDownloadDay": pick("down"), "topUploadDay": pick("up"),
        "busiestDay": max(dl, key=lambda e: e["upCount"] + e["downCount"]) if dl else None,
        "totals": {"transfers": len(hist), "up": sum(r["size"] for r in hist if r["dir"] == "up"),
                   "down": sum(r["size"] for r in hist if r["dir"] == "down"), "errors": sum(bool(r.get("error")) for r in hist),
                   "since": min((r["t"] for r in hist), default=None)},
        "biggestTransfers": sorted(hist, key=lambda r: r["size"], reverse=True)[:10],
        "mostDownloaded": [{"drive": k[0], "name": k[1], "count": v[0], "bytes": v[1]} for k, v in
                           sorted(_count_names(hist, "down").items(), key=lambda kv: kv[1], reverse=True)[:10]],
        "topFolders": sorted(folders.values(), key=lambda e: e["bytes"], reverse=True)[:10],
        "cacheFiles": n, "cacheBiggest": [{"drive": did, "path": r, "disk": sz} for sz, did, r in big],
        "cacheByFolder": sorted(({"drive": k[0], "folder": k[1], "disk": v} for k, v in per_top.items()),
                                key=lambda e: e["disk"], reverse=True)[:12],
        "quota": {did: ABOUT.get(did) for did in drive_ids if ABOUT.get(did)},
    }


DISK = {}   # drive id -> {file path (NFC): bytes of it really on this disk}, from the last cache_walk (Analyze, DP-76)


def cache_walk(d):
    """Biggest files and space per top-level folder of one drive's local cache (local disk only). Fills DISK."""
    base, big, top, n, files = C.cache_dir(d), [], {}, 0, {}
    for root, _, names in os.walk(base):
        for nm in names:
            fp = os.path.join(root, nm)
            try:
                st = os.stat(fp)
            except OSError:
                continue
            sz = st.st_blocks * 512; n += 1
            rel = os.path.relpath(fp, base); t = rel.split("/")[0] if "/" in rel else ""
            top[t] = top.get(t, 0) + sz
            big.append((sz, rel))
            # cache files are sparse (st_size = whole file), blocks are rounded up: the smaller one is the content
            files[unicodedata.normalize("NFC", rel)] = min(sz, st.st_size)
    DISK[d["id"]] = files
    return {"big": sorted(big, reverse=True)[:15], "top": top, "n": n, "disk": sum(top.values())}


def stats_worker():
    while True:
        try:
            ds = C.drives(False)
            ids = [d["id"] for d in ds]
            hist = [r for r in read_history() if r["drive"] in ids]
            caches = {d["id"]: cache_walk(d) for d in ds}
            out = {"": compute_stats(hist, caches, ids)}
            for did in ids:
                out[did] = compute_stats([r for r in hist if r["drive"] == did], caches, [did])
            STATS.clear(); STATS.update(out)
        except Exception as e:
            print(time.strftime("%F %T"), "stats error:", e, flush=True)
        STATS_NOW.wait(600)
        STATS_NOW.clear()


# ---------------------------------------------------------------- folder sizes (provider API, cached for 6 h)
DIRSIZES, DIRSIZE_LOCK, DIRSIZE_Q = C.read_json(DIRSIZE_FILE, {}), threading.Lock(), deque()
DIRSIZE_TTL = 6 * 3600


def dirsize_worker():
    while True:
        try:
            key = DIRSIZE_Q.popleft()
        except IndexError:
            time.sleep(0.5); continue
        d, rel = C.split_key(key)
        if d is None or not online(d):
            continue
        try:
            sz = C.rc("operations/size", timeout=600, fs=C.fs_of(d, rel))
        except Exception:
            continue
        with DIRSIZE_LOCK:
            DIRSIZES[key] = {"at": time.time(), "bytes": sz.get("bytes", 0), "count": sz.get("count", 0)}
            snapshot = dict(DIRSIZES)
        save_json(DIRSIZE_FILE, snapshot)


def dir_size(key, can_fetch):
    with DIRSIZE_LOCK:
        hit = DIRSIZES.get(key)
    if can_fetch and (not hit or time.time() - hit["at"] > DIRSIZE_TTL):
        if key not in DIRSIZE_Q:
            DIRSIZE_Q.append(key)
        return hit, True
    return hit, False


# ---------------------------------------------------------------- thumbnails (Quick Look on the cache copy)
THUMB_SEM = threading.Semaphore(2)


PREVIEW_MAX, AUTO_MAX = 200 << 20, 10 << 20   # largest file fetched for a preview: on request / images shown by themselves
PREVIEW_RE = re.compile(r"\.(png|jpe?g|gif|heic|heif|webp|tiff?|bmp|pdf|mp4|mov|m4v|docx?|xlsx?|pptx?|key|pages|numbers|rtf)$", re.I)
TEXT_RE = re.compile(r"\.(txt|md|csv|tsv|json|jsonl|log|ya?ml|sql|py|sh|js|ts|css|html?|xml|plist|eml|ini|conf|cfg|toml|svg|java|cs|rb|go|r|ipynb|srt|vtt)$", re.I)


def quicklook(src, name, px):
    """PNG of a local file made by Quick Look, kept as <name>.png. None if it cannot show this type."""
    out = os.path.join(THUMBS, name + ".png")
    if not os.path.exists(out):
        with tempfile.TemporaryDirectory() as tmp:
            with THUMB_SEM:
                subprocess.run(["qlmanage", "-t", "-s", str(px), "-o", tmp, src], capture_output=True, timeout=30)
            made = [f for f in os.listdir(tmp) if f.endswith(".png")]
            if not made:
                return None
            os.makedirs(THUMBS, exist_ok=True)
            shutil.move(os.path.join(tmp, made[0]), out)
    return open(out, "rb").read()


def cached_file(d, rel):
    """Path of the complete local copy of a file, or None."""
    try:
        size = json.load(open(os.path.join(C.meta_dir(d), rel))).get("Size", -2)
    except (OSError, ValueError):
        return None
    return os.path.join(C.cache_dir(d), rel) if C.local_state(d, rel, size)[0] == "ok" else None


def thumbnail(key):
    d, rel = C.split_key(key)
    src = cached_file(d, rel) if d and rel else None
    if not src or not C.MAC:  # thumbnails come from Quick Look (qlmanage); the page shows the file icon instead
        return None
    return quicklook(src, hashlib.sha1(f"{key}|{os.path.getmtime(src)}".encode()).hexdigest(), 256)


def preview_png(key, big=False, auto=False):
    """Picture of any scanned file, also one that is only in the cloud: it is read into a temporary folder by a separate
    rclone, so it lands neither in the cache nor in the download history. Copies with the same hash share the picture.
    auto: shown without a click, so only local files and images up to 10 MB."""
    d, rel = C.split_key(key)
    if not d or not rel or not C.MAC or not PREVIEW_RE.search(rel):
        return None
    f = next((f for f in (ops.load_index(d["id"]) or {"files": []})["files"] if f[0] == rel), None)
    if not f:
        return None
    px = 1000 if big else 256
    name = hashlib.sha1(f"{f[3] or key + f[2]}|{os.path.splitext(rel)[1].lower()}|{px}".encode()).hexdigest()
    have = os.path.join(THUMBS, name + ".png")
    if os.path.exists(have):
        return open(have, "rb").read()
    src = cached_file(d, rel)
    if src:
        return quicklook(src, name, px)
    if not online(d) or f[1] > (AUTO_MAX if auto else PREVIEW_MAX) or auto and not ops.IMAGE_RE.search(rel):
        return None
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "preview" + os.path.splitext(rel)[1])
        with open(src, "wb") as out:
            ok = subprocess.run([C.rclone_bin(), "cat", C.fs_of(d, rel)], stdout=out, stderr=subprocess.DEVNULL, timeout=180).returncode == 0
        return quicklook(src, name, px) if ok and os.path.getsize(src) == f[1] else None


def preview_text(key):
    """{"text"} = start of a text file, {"files", "total"} = what a folder holds (from the scan), {} = nothing to show."""
    d, rel = C.split_key(key)
    if not d or not rel:
        return {}
    files = (ops.load_index(d["id"]) or {"files": []})["files"]
    if not any(f[0] == rel for f in files):
        inside = [[f[0][len(rel) + 1:], f[1]] for f in files if f[0].startswith(rel + "/")]
        return {"files": inside[:200], "total": len(inside)} if inside else {}
    if not TEXT_RE.search(rel):
        return {}
    src = cached_file(d, rel)
    if src:
        raw = open(src, "rb").read(64 << 10)
    elif online(d):
        raw = subprocess.run([C.rclone_bin(), "cat", "--count", str(64 << 10), C.fs_of(d, rel)], capture_output=True, timeout=60).stdout
    else:
        return {}
    return {"text": raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "replace")}


# ---------------------------------------------------------------- explorer
BROWSE_CACHE, BROWSE_LOCK = C.read_json(BROWSE_CACHE_FILE, {}), threading.Lock()


def _store_listing(key, items, at):
    with BROWSE_LOCK:
        BROWSE_CACHE[key] = {"at": at, "items": items}
        if len(BROWSE_CACHE) > 2000:  # keep the cache file small: drop the oldest listings
            for k in sorted(BROWSE_CACHE, key=lambda k: BROWSE_CACHE[k]["at"])[:500]:
                del BROWSE_CACHE[k]
        snapshot = dict(BROWSE_CACHE)
    save_json(BROWSE_CACHE_FILE, snapshot)


def local_listing(d, rel):
    """Folder listing from the drive's local cache dir (offline drives; local disk, never the network)."""
    base = os.path.join(C.cache_dir(d), rel)
    items = []
    try:
        names = os.listdir(base)
    except OSError:
        return []
    for n in names:
        p = os.path.join(base, n)
        r = f"{rel}/{n}" if rel else n
        try:
            st = os.stat(p)
        except OSError:
            continue
        isdir = os.path.isdir(p)
        size = 0
        if not isdir:
            try:
                size = json.load(open(os.path.join(C.meta_dir(d), r))).get("Size", st.st_size)
            except (OSError, ValueError):
                size = st.st_size
        items.append({"Name": n, "Path": r, "IsDir": isdir, "Size": -1 if isdir else size,
                      "ModTime": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%dT%H:%M:%S")})
    return items


def browse_drives():
    st, pins = C.state(), C.lines(C.PINS)
    entries = []
    for d in C.drives():
        s, p, q = st.get(d["id"], {}), C.provider(d), ABOUT.get(d["id"]) or {}
        key = f"{d['id']}:"
        entries.append({"name": d["name"], "path": key, "isDir": True, "isDrive": True, "drive": d["id"],
                        "provider": d.get("provider", ""), "providerName": p["name"], "color": p["color"],
                        "mode": s.get("mode", "stopped"), "error": s.get("error", ""), "quota": q or None,
                        "size": q.get("used"), "count": None, "mtime": 0, "kind": p["name"], "local": "",
                        "disk": 0, "pinned": key in pins, "inherited": False, "noPin": True, "onlineOnly": bool(d.get("onlineOnly"))})
    return {"path": "", "root": True, "entries": entries, "fetchedAt": int(time.time()), "sizesPending": 0}


def browse_key(key, fresh=False):
    d, rel = C.split_key(key)
    if d is None:
        raise C.NotFound("notFound")
    mode = drive_mode(d)
    with BROWSE_LOCK:
        hit = BROWSE_CACHE.get(key)
    source, err = "cloud", ""
    if mode != "online":
        # offline / error / connecting / stopped: never call rc for it -> last listing, else the local cache dir
        local = local_listing(d, rel)
        if hit:  # last listing + whatever was downloaded since (union by name)
            names = {i["Name"] for i in hit["items"]}
            items, at, source = hit["items"] + [i for i in local if i["Name"] not in names], hit["at"], "cache"
        else:
            items, at, source = local, time.time(), "local"
    elif hit and not fresh and time.time() - hit["at"] < BROWSE_TTL:
        items, at = hit["items"], hit["at"]
    else:
        at = time.time()
        try:
            items = C.rc("operations/list", timeout=30, fs=d["remote"], remote=rel, opt={"noMimeType": True}).get("list", [])
            _store_listing(key, items, at)
        except Exception as e:  # provider or rclone unreachable: last listing, else the local cache dir
            err = str(e)[:200]
            items, at, source = (hit["items"], hit["at"], "cache") if hit else (local_listing(d, rel), time.time(), "local")
    out = shape(d, rel, items, at, can_fetch=mode == "online")
    out.update(source=source, mode=mode, driveError=C.state().get(d["id"], {}).get("error", ""), listError=err,
               publicLink=(features(d) if mode == "online" else FSINFO.get(d["id"], {})).get("publicLink"))
    return out


def shape(d, rel, items, fetched_at, can_fetch=True):
    """Shape a folder listing (from the rclone API, so the Explorer works even while the mount is busy)."""
    pins, ex = C.lines(C.PINS), C.lines(C.EXCLUDES)
    key0 = C.key_of(d, rel)
    inherited = key0 not in pins and C.offline(key0, pins, ex)
    no_pin = bool(d.get("onlineOnly"))
    entries = []
    for it in items:
        if it["Name"].startswith("."):
            continue
        r = it["Path"]
        k = C.key_of(d, r)
        mt = it.get("ModTime", "")[:19]
        try:
            mtime = int(time.mktime(time.strptime(mt, "%Y-%m-%dT%H:%M:%S"))) if mt else 0
        except ValueError:
            mtime = 0
        e = {"name": it["Name"], "path": k, "rel": r, "drive": d["id"], "isDir": it["IsDir"], "size": it.get("Size", 0),
             "mtime": mtime, "pinned": k in pins, "inherited": k not in pins and C.offline(k, pins, ex), "noPin": no_pin,
             "ext": "" if it["IsDir"] else os.path.splitext(it["Name"])[1][1:].upper()}
        if it["IsDir"]:
            hit, stale = dir_size(k, can_fetch)
            e.update(size=hit["bytes"] if hit else None, count=hit["count"] if hit else None, sizePending=stale,
                     disk=walk_disk(os.path.join(C.cache_dir(d), r)), local="")
        else:
            e["local"], e["disk"] = C.local_state(d, r, e["size"])
        entries.append(e)
    entries.sort(key=lambda x: (not x["isDir"], x["name"].lower()))
    return {"path": key0, "drive": d["id"], "rel": rel, "cacheDir": os.path.join(C.cache_dir(d), rel), "inherited": inherited, "noPin": no_pin, "entries": entries,
            "fetchedAt": int(fetched_at or time.time()), "sizesPending": sum(bool(e.get("sizePending")) for e in entries)}


# ---------------------------------------------------------------- cache invalidation after copy/move/delete jobs
def changed(keys):
    with BROWSE_LOCK:
        for k in keys:
            BROWSE_CACHE.pop(k, None)
        snapshot = dict(BROWSE_CACHE)
    save_json(BROWSE_CACHE_FILE, snapshot)
    with DIRSIZE_LOCK:
        for k in keys:  # the folder and every folder above it changed size
            d, rel = C.split_key(k)
            while d is not None:
                DIRSIZES.pop(C.key_of(d, rel), None)
                if not rel:
                    break
                rel = rel_parent(rel)
        snapshot = dict(DIRSIZES)
    save_json(DIRSIZE_FILE, snapshot)


ops.on_changed = changed

# ---------------------------------------------------------------- backend features (operations/fsinfo, once per drive)
FSINFO = {}


def features(d):
    if d["id"] not in FSINFO and online(d):
        try:
            fi = C.rc("operations/fsinfo", timeout=20, fs=d["remote"])
            FSINFO[d["id"]] = {"publicLink": bool(fi.get("Features", {}).get("PublicLink")), "hashes": fi.get("Hashes") or []}
        except Exception:
            return {}
    return FSINFO.get(d["id"], {})


# ---------------------------------------------------------------- storage analyzer: one folder + its children
ANALYZE_Q = deque()


def disk_tree(did, rel):
    """Bytes on this disk two levels below rel: {child: {"bytes", "kids": {grand: bytes}}}, names NFC. None = not
    measured yet (stats_worker walks the cache at start and every 10 minutes)."""
    files = DISK.get(did)
    if files is None:
        return None
    pre, out = unicodedata.normalize("NFC", rel + "/" if rel else ""), {}
    for path, b in files.items():
        if path.startswith(pre):
            a, _, rest = path[len(pre):].partition("/")
            c = out.setdefault(a, {"bytes": 0, "kids": {}})
            c["bytes"] += b
            if rest:
                g = rest.split("/", 1)[0]
                c["kids"][g] = c["kids"].get(g, 0) + b
    return out


def on_disk(tree, name, kid=None):
    """disk_tree lookup: bytes, or None while not measured."""
    if tree is None:
        return None
    c = tree.get(unicodedata.normalize("NFC", name)) or {"bytes": 0, "kids": {}}
    return c["bytes"] if kid is None else c["kids"].get(unicodedata.normalize("NFC", kid), 0)


def biggest(items, n):
    """The n biggest by cloud size plus the n biggest by space on this disk (each Analyze filter has its own top)."""
    top = sorted(items, key=lambda e: -(e["size"] or 0))[:n]
    seen = {e["path"] for e in top}
    return top + [e for e in sorted(items, key=lambda e: -(e.get("disk") or 0))[:n] if e.get("disk") and e["path"] not in seen]


def analyze_worker():
    while True:
        try:
            key = ANALYZE_Q.popleft()
        except IndexError:
            time.sleep(0.5); continue
        d, _ = C.split_key(key)
        if d is None or not online(d):
            continue
        try:
            browse_key(key)  # caches the listing and queues its folder sizes
        except Exception:
            pass


def analyze(key):
    """Children of a folder with sizes (operations/size cache, else the scan index) + the biggest children's children
    (sunburst ring 2). Missing listings are fetched in the background; the page polls while 'pending'."""
    top = browse_key(key)
    d, rel = C.split_key(key)
    tree, idx = ops.index_tree(d["id"], rel)
    disk = disk_tree(d["id"], rel)
    can = online(d)
    pending = top.get("sizesPending", 0)
    for e in top["entries"]:
        e["disk"] = on_disk(disk, e["name"])
        t = (tree or {}).get(e["name"])
        if e["isDir"] and e["size"] is None and t:
            e.update(size=t["bytes"], count=t["count"], sizeFrom="index")
    dirs = biggest([e for e in top["entries"] if e["isDir"]], 12)
    rings = {}
    for e in dirs:
        t = (tree or {}).get(e["name"])
        with BROWSE_LOCK:
            hit = BROWSE_CACHE.get(e["path"])
        if hit:
            kids = shape(d, e["rel"], hit["items"], hit["at"], can_fetch=can and len(hit["items"]) <= 40)["entries"]
            ring = [{"name": k["name"], "path": k["path"], "isDir": k["isDir"],
                     "size": k["size"] if k["size"] is not None else (t or {}).get("kids", {}).get(k["name"])} for k in kids]
        elif t:
            ring = [{"name": n, "path": C.key_of(d, f"{e['rel']}/{n}"), "isDir": None, "size": b} for n, b in t["kids"].items()]
        else:
            ring = None
            if can and e["path"] not in ANALYZE_Q:
                ANALYZE_Q.append(e["path"]); pending += 1
        if ring is not None:
            for k in ring:
                k["disk"] = on_disk(disk, e["name"], k["name"])
            rings[e["path"]] = biggest([r for r in ring if (r["size"] or 0) > 0], 40)
            pending += sum(1 for r in ring if r["size"] is None and r["isDir"])
    top.update(rings=rings, pending=pending, index=idx, diskReady=disk is not None)
    return top


def drive_total(d):
    """(bytes, source) of a whole drive: a complete scan index, else the provider's quota (whole account only, i.e.
    a remote without a sub-folder), else its folder size. An offline drive never triggers a provider request."""
    info = ops.index_info(d["id"]) if ops.load_index(d["id"]) else None
    if info and info.get("complete"):
        return info["bytes"], "index"
    q = ABOUT.get(d["id"]) or {}
    if q.get("used") is not None and d["remote"].endswith(":"):  # cheap: no recursive listing of a big drive
        return q["used"], "quota"
    hit, stale = dir_size(f"{d['id']}:", online(d))
    if hit:
        return hit["bytes"], "size"
    if info:
        return info["bytes"], "index"
    return None, "pending" if stale else ""


def analyze_all():
    """Analyze > All drives: ring 1 = drives, ring 2 = each drive's top-level folders."""
    entries, rings, pending = [], {}, 0
    for d in C.drives():
        key = f"{d['id']}:"
        size, src = drive_total(d)
        pending += src == "pending"
        disk = disk_tree(d["id"], "")
        p = C.provider(d)
        entries.append({"name": d["name"], "path": key, "rel": "", "drive": d["id"], "isDir": True, "isDrive": True,
                        "size": size, "disk": None if disk is None else sum(c["bytes"] for c in disk.values()),
                        "sizeFrom": src, "provider": d.get("provider", ""), "color": p["color"],
                        "mode": drive_mode(d)})
        with BROWSE_LOCK:
            hit = BROWSE_CACHE.get(key)
        tree, _ = ops.index_tree(d["id"], "")
        if hit:
            kids = shape(d, "", hit["items"], hit["at"], can_fetch=online(d) and len(hit["items"]) <= 40)["entries"]
            ring = [{"name": k["name"], "path": k["path"], "isDir": k["isDir"],
                     "size": k["size"] if k["size"] is not None else ((tree or {}).get(k["name"]) or {}).get("bytes")} for k in kids]
        elif tree:
            ring = [{"name": n, "path": C.key_of(d, n), "isDir": t["isDir"], "size": t["bytes"]} for n, t in tree.items()]
        else:
            ring = []
            if online(d) and key not in ANALYZE_Q:
                ANALYZE_Q.append(key); pending += 1
        for k in ring:
            k["disk"] = on_disk(disk, k["name"])
        rings[key] = biggest([r for r in ring if (r["size"] or 0) > 0], 40)
    return {"path": "", "all": True, "entries": entries, "rings": rings, "pending": pending, "mode": "online",
            "diskReady": all(d["id"] in DISK for d in C.drives())}


def report_all(limit=200, where=""):
    """Large files + junk across every scanned drive."""
    large, junk, jc, jb, scanned = [], [], 0, 0, {}
    for d in C.drives(False):
        r = ops.report(d["id"], limit, where, DISK.get(d["id"]))
        if not r["indexed"]:
            continue
        scanned[d["id"]] = r["indexed"]
        large += [dict(f, drive=d["id"]) for f in r["large"]]
        junk += [dict(f, drive=d["id"]) for f in r["junk"]]
        jc += r["junkCount"]; jb += r["junkBytes"]
    return {"all": True, "scanned": scanned, "indexed": next(iter(scanned.values()), None),
            "large": sorted(large, key=lambda f: -f["size"])[:limit], "junk": junk[:1000], "junkCount": jc, "junkBytes": jb}


# ---------------------------------------------------------------- health per drive (mount failure reason)
def health():
    rc_lines, app_lines = tail(C.LOG_RCLONE, 4000), tail(C.LOG_APP, 2000)
    st, out = C.state(), []
    for d in C.drives(False):
        s = st.get(d["id"], {})
        rname = d["remote"].split(":")[0]
        needles = (d["remote"].rstrip("/"), f"{rname}{{", C.mount_path(d), os.path.realpath(C.mount_path(d)))
        errs = []
        for l in rc_lines:
            if ERR_RE.search(l) and any(n and n in l for n in needles):
                errs.append(("rclone", l))
        for l in app_lines:
            if f" {d['id']}: " in l and re.search(r"fail|error|offline|vanish|could not", l, re.I):
                errs.append(("drivepinner", l))
        last = []
        for src, l in errs:
            m = re.match(r"^(\d{4}[/-]\d\d[/-]\d\d \d\d:\d\d:\d\d)\s*(.*)$", l)
            whn, msg = (m.group(1).replace("/", "-"), m.group(2)) if m else ("", l)
            msg = SECRET_RE.sub(r"\1=***", re.sub(r"^(ERROR|CRITICAL|NOTICE|INFO)\s*:\s*", "", msg))
            last.append({"source": src, "when": whn, "message": msg[:400]})
        last.sort(key=lambda e: e["when"])
        out.append({"id": d["id"], "mode": s.get("mode", "stopped") if d.get("enabled", True) else "disabled",
                    "error": s.get("error", ""), "since": s.get("since"), "remountQueued": d["id"] in C.lines(C.REMOUNT),
                    "lastErrors": last[-6:][::-1]})
    return out


# ---------------------------------------------------------------- drives management
def remotes():
    """rclone remotes not added yet: names and types only (never tokens or other secrets)."""
    out = subprocess.run([C.rclone_bin(), "config", "dump"], capture_output=True, text=True, timeout=20).stdout
    conf = json.loads(out or "{}")
    used = {d["remote"].split(":")[0] for d in C.drives(False)}
    return [{"name": n, "type": c.get("type", ""), "providerName": C.PROVIDERS.get(c.get("type", ""), {}).get("name", c.get("type", "")),
             "added": n in used} for n, c in sorted(conf.items())]


def add_drive(body):
    remote = str(body.get("remote", "")).strip()
    name = str(body.get("name", "")).strip()[:60]
    mount = str(body.get("mount", "")).strip()
    if not re.match(r"^[\w.\- ]+:[^\0]*$", remote if ":" in remote else remote + ":"):
        raise C.UserError("badRemote")
    if mount and not (mount.startswith("~/") or mount.startswith("/")):
        raise C.UserError("mountPath")
    mp = os.path.expanduser(mount) if mount else ""
    if mp and os.path.realpath(mp) in {os.path.realpath(C.mount_path(d)) for d in C.drives(False)}:
        raise C.UserError("mountInUse")
    if mp and os.path.isdir(mp) and os.listdir(mp):
        raise C.UserError("mountNotEmpty")
    before = {d["id"] for d in C.drives(False)}
    try:
        cli.add_drive(remote, name, mount)
    except SystemExit as e:
        raise ValueError(str(e)) from None
    ds = C.drives(False)
    new = next((d for d in ds if d["id"] not in before), None)
    if new and body.get("onlineOnly"):
        new["onlineOnly"] = True
        C.save_drives(ds)
    return new


def add_crypt(body):
    """Encrypted folder: an rclone crypt remote on top of a folder of an existing drive, added as a new drive.
    The password goes to rclone (config/create with obscure) and nowhere else: not logged, not returned, not stored here."""
    base, brel = C.split_key(str(body.get("base", "")))
    if base is None:
        raise C.NotFound("cryptWhere")
    if base.get("provider") == "crypt":
        raise C.UserError("cryptBase")
    sub = C.clean_rel(str(body.get("sub", "")).strip())
    if sub is None:
        raise C.UserError("badFolderName")
    rel = "/".join(p for p in (brel, sub) if p)
    pw = str(body.get("password", ""))
    if len(pw) < 8:
        raise C.UserError("passwordShort")
    name = str(body.get("name", "")).strip()[:60] or f"{base['name']} (encrypted)"
    rname = "dpcrypt-" + (re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30] or "drive")
    conf = json.loads(subprocess.run([C.rclone_bin(), "config", "dump"], capture_output=True, text=True, timeout=20).stdout or "{}")
    n, base_name = 2, rname
    while rname in conf:
        rname = f"{base_name}-{n}"; n += 1
    mount = str(body.get("mount", "")).strip()
    if mount and not (mount.startswith("~/") or mount.startswith("/")):
        raise C.UserError("mountPath")
    if not mount and ISOLATED:
        mount = f"{os.path.dirname(C.CONF)}/mnt-{rname}"
    C.rc("config/create", timeout=30, name=rname, type="crypt",
         parameters={"remote": C.fs_of(base, rel), "password": pw, "filename_encryption": "standard",
                     "directory_name_encryption": "true"},
         opt={"obscure": True, "nonInteractive": True, "noOutput": True})
    pw = body["password"] = None
    before = {d["id"] for d in C.drives(False)}
    try:
        cli.add_drive(rname + ":", name, mount)
    except SystemExit as e:
        raise ValueError(str(e)) from None
    ds = C.drives(False)
    new = next((d for d in ds if d["id"] not in before), None)
    if new:
        new["base"] = base["id"]
        new["onlineOnly"] = bool(body.get("onlineOnly"))
        C.save_drives(ds)
    C.log(f"encrypted drive {rname} added on {C.key_of(base, rel)}")
    return new


def update_drive(body):
    ds = C.drives(False)
    d = next((d for d in ds if d["id"] == body.get("id")), None)
    if not d:
        raise C.NotFound("unknownDrive")
    if "name" in body:
        n = str(body["name"]).strip()[:60]
        if n:
            d["name"] = n
    if "onlineOnly" in body:
        d["onlineOnly"] = bool(body["onlineOnly"])
    if "enabled" in body:
        d["enabled"] = bool(body["enabled"])
    C.save_drives(ds)
    cli.link_unified()
    return d


# ---------------------------------------------------------------- LAN access
LAN = {"server": None, "error": "", "host": "", "ips": [], "at": 0}
LAN_LOCK = threading.Lock()


def lan_names():
    if time.time() - LAN["at"] > 60:
        if C.MAC:
            host = subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True, text=True).stdout.strip() \
                or socket.gethostname().split(".")[0]
            ips = re.findall(r"inet (\d+\.\d+\.\d+\.\d+)", subprocess.run(["ifconfig"], capture_output=True, text=True).stdout)
        else:  # in a container the host's name comes from DRIVEPINNER_HOST (compose), not the container's id
            host = os.environ.get("DRIVEPINNER_HOST", "").removesuffix(".local") or socket.gethostname().split(".")[0]
            ips = []
        LAN.update(host=host, ips=[i for i in ips if not i.startswith("127.")], at=time.time())
    return LAN["host"], LAN["ips"]


def lan_url():
    host, _ = lan_names()
    return f"http://{host}.local:{PORT}/?t={lan_token()}"


def lan_status():
    host, ips = lan_names()
    return {"enabled": lan_on(), "listening": C.CONTAINER or LAN["server"] is not None, "error": LAN["error"],
            "host": f"{host}.local:{PORT}", "ips": [f"{i}:{PORT}" for i in ips], "container": C.CONTAINER}


def set_lan_token(new=None):
    s = C.settings()
    s["lanToken"] = new if new is not None else secrets.token_urlsafe(24)
    C.write_json(C.SETTINGS_FILE, s)
    return s["lanToken"]


def lan_sync():
    """Start/stop the 0.0.0.0 listener to match settings.lanAccess."""
    s = C.settings()
    with LAN_LOCK:
        want = bool(s["lanAccess"]) and not C.CONTAINER  # the container's only listener is on 0.0.0.0 already
        if want and not s.get("lanToken"):
            set_lan_token()
        if want and LAN["server"] is None:
            try:
                srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
                LAN.update(server=srv, error="")
                threading.Thread(target=srv.serve_forever, daemon=True).start()
            except OSError as e:
                LAN["error"] = str(e)
        elif not want and LAN["server"] is not None:
            srv, LAN["server"] = LAN["server"], None
            threading.Thread(target=lambda: (srv.shutdown(), srv.server_close()), daemon=True).start()
    if os.path.exists(serves.FILE):  # WebDAV shares listen on the LAN only while LAN access is on
        threading.Thread(target=lambda: _quiet(serves.ensure), daemon=True).start()


def _quiet(fn):
    try:
        fn()
    except Exception as e:
        C.log(f"{getattr(fn, '__name__', 'task')}: {e}")


# ---------------------------------------------------------------- background: error notifications, watchdog
def watch_issues():
    """Notify about issues that need the user (errors() decides which), each at most once in 6 hours."""
    sent = None
    while True:
        time.sleep(3)
        snap = SNAP["status"]
        if not snap:
            continue
        alerts = [e for e in snap.get("errors", []) if e["alert"]]
        if sent is None:  # after a start: what is already on the Issues page is not news
            sent = {e["id"]: time.time() for e in alerts}
        for e in alerts:
            if time.time() - sent.get(e["id"], 0) > 6 * 3600:
                sent[e["id"]] = time.time()
                C.notify(C.tr(f"{e['source']} error", f"{e['source']} hatası"),
                         ": ".join(e["items"][:1] + [e["message"]]), "error" if e["level"] == "critical" else "warning")


def watchdog():
    """Finder does not relaunch a Finder Sync extension that died; re-enabling it does. After a reboot launchd
    sometimes skips agents without RunAtLoad: load them back."""
    run = lambda *a: subprocess.run(list(a), capture_output=True, timeout=15)
    while True:
        time.sleep(20)
        try:
            if run("pgrep", "-x", "Finder").returncode == 0 and run("pgrep", "-f", "DrivePinnerFinder.appex").returncode:
                run("pluginkit", "-e", "ignore", "-i", EXT_ID); time.sleep(1)
                run("pluginkit", "-e", "use", "-i", EXT_ID)
                C.log("web watchdog: Finder extension restarted")
            uid = os.getuid()
            for role in ("service", "queue", "daily", "sync", "menubar"):
                if role == "service" and svccontrol.wanted() == svccontrol.STOPPED:
                    continue
                label, plist = f"{C.LABEL}.{role}", f"{C.HOME}/Library/LaunchAgents/{C.LABEL}.{role}.plist"
                if os.path.exists(plist) and run("launchctl", "print", f"gui/{uid}/{label}").returncode:
                    run("launchctl", "bootstrap", f"gui/{uid}", plist)
                    C.log(f"web watchdog: {label} was not loaded, bootstrapped")
        except Exception as e:
            C.log(f"web watchdog error: {e}")


def apply_daily_time(s):
    plist = f"{C.HOME}/Library/LaunchAgents/{C.LABEL}.daily.plist"
    if ISOLATED or not C.MAC or not os.path.exists(plist):  # Docker: the supervisor reads the time from settings
        return
    subprocess.run(["/usr/libexec/PlistBuddy", "-c", f"Set :StartCalendarInterval:Hour {s['dailyHour']}",
                    "-c", f"Set :StartCalendarInterval:Minute {s['dailyMinute']}", plist], capture_output=True)
    uid = os.getuid()
    subprocess.run(["launchctl", "bootout", f"gui/{uid}/{C.LABEL}.daily"], capture_output=True)
    subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", plist], capture_output=True)


# ---------------------------------------------------------------- QR code (byte mode, ECC level M, versions 1-10)
# Compact port of Nayuki's qrcodegen: enough for the LAN URL (~80 bytes), rendered as SVG for the Settings page.
_QR_ECC = [10, 16, 26, 18, 24, 16, 18, 22, 22, 26]   # ECC codewords per block, level M, versions 1..10
_QR_BLOCKS = [1, 1, 1, 2, 2, 4, 4, 4, 5, 5]


def _gf_mul(x, y):
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _rs_divisor(n):
    res, root = [0] * (n - 1) + [1], 1
    for _ in range(n):
        for j in range(n):
            res[j] = _gf_mul(res[j], root)
            if j + 1 < n:
                res[j] ^= res[j + 1]
        root = _gf_mul(root, 0x02)
    return res


def _rs_remainder(data, div):
    res = [0] * len(div)
    for b in data:
        f = b ^ res.pop(0)
        res.append(0)
        for i, c in enumerate(div):
            res[i] ^= _gf_mul(c, f)
    return res


def _qr_raw_modules(ver):
    r = (16 * ver + 128) * ver + 64
    if ver >= 2:
        na = ver // 7 + 2
        r -= (25 * na - 10) * na - 55
        if ver >= 7:
            r -= 36
    return r


def qr_matrix(text):
    data = text.encode()
    for ver in range(1, 11):
        cap = _qr_raw_modules(ver) // 8 - _QR_ECC[ver - 1] * _QR_BLOCKS[ver - 1]
        if 4 + 8 + len(data) * 8 <= cap * 8:
            break
    else:
        raise C.UserError("qrTooLong")
    bits = [0, 1, 0, 0] + [(len(data) >> i) & 1 for i in range(7, -1, -1)]
    for b in data:
        bits += [(b >> i) & 1 for i in range(7, -1, -1)]
    bits += [0] * min(4, cap * 8 - len(bits))
    bits += [0] * (-len(bits) % 8)
    cw = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = 0xEC
    while len(cw) < cap:
        cw.append(pad); pad ^= 0xEC ^ 0x11
    # split into blocks, add ECC, interleave
    nb, ecl = _QR_BLOCKS[ver - 1], _QR_ECC[ver - 1]
    raw = _qr_raw_modules(ver) // 8
    nshort, slen = nb - raw % nb, raw // nb
    div, blocks, k = _rs_divisor(ecl), [], 0
    for i in range(nb):
        dat = cw[k:k + slen - ecl + (0 if i < nshort else 1)]
        k += len(dat)
        ecc = _rs_remainder(dat, div)
        if i < nshort:
            dat = dat + [0]
        blocks.append(dat + ecc)
    final = [blk[i] for i in range(len(blocks[0])) for j, blk in enumerate(blocks) if i != slen - ecl or j >= nshort]
    size = ver * 4 + 17
    mod = [[False] * size for _ in range(size)]
    fn = [[False] * size for _ in range(size)]

    def setf(x, y, v):
        mod[y][x] = v; fn[y][x] = True
    for i in range(size):
        setf(6, i, i % 2 == 0); setf(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                if 0 <= cx + dx < size and 0 <= cy + dy < size:
                    setf(cx + dx, cy + dy, max(abs(dx), abs(dy)) not in (2, 4))
    if ver > 1:
        na = ver // 7 + 2
        step = (ver * 8 + na * 3 + 5) // (na * 4 - 4) * 2
        pos = [6] + sorted(size - 7 - i * step for i in range(na - 1))
        for i, x in enumerate(pos):
            for j, y in enumerate(pos):
                if (i, j) in ((0, 0), (0, na - 1), (na - 1, 0)):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        setf(x + dx, y + dy, max(abs(dx), abs(dy)) != 1)
    if ver >= 7:
        rem = ver
        for _ in range(12):
            rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
        vb = ver << 12 | rem
        for i in range(18):
            b, a, c = (vb >> i) & 1 == 1, size - 11 + i % 3, i // 3
            setf(a, c, b); setf(c, a, b)

    def format_bits(mask):
        d = (0 << 3) | mask  # level M = 0b00
        rem = d
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 0x537)
        fb = (d << 10 | rem) ^ 0x5412
        g = lambda i: (fb >> i) & 1 == 1
        for i in range(6):
            setf(8, i, g(i))
        setf(8, 7, g(6)); setf(8, 8, g(7)); setf(7, 8, g(8))
        for i in range(9, 15):
            setf(14 - i, 8, g(i))
        for i in range(8):
            setf(size - 1 - i, 8, g(i))
        for i in range(8, 15):
            setf(8, size - 15 + i, g(i))
        setf(8, size - 8, True)
    format_bits(0)
    i, right = 0, size - 1
    while right >= 1:
        if right == 6:
            right = 5
        for vert in range(size):
            for j in range(2):
                x = right - j
                y = size - 1 - vert if ((right + 1) & 2) == 0 else vert
                if not fn[y][x] and i < len(final) * 8:
                    mod[y][x] = (final[i >> 3] >> (7 - (i & 7))) & 1 == 1
                    i += 1
        right -= 2
    masks = [lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0,
             lambda x, y: (x + y) % 3 == 0, lambda x, y: (x // 3 + y // 2) % 2 == 0,
             lambda x, y: x * y % 2 + x * y % 3 == 0, lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
             lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0]

    def apply(m):
        for y in range(size):
            for x in range(size):
                if not fn[y][x] and masks[m](x, y):
                    mod[y][x] = not mod[y][x]

    def penalty():  # runs, 2x2 blocks and dark/light balance (finder-like pattern rule left out)
        p = 0
        for grid in (mod, list(map(list, zip(*mod)))):
            for row in grid:
                run, prev = 0, None
                for v in row + [None]:
                    if v == prev:
                        run += 1
                    else:
                        if run >= 5:
                            p += run - 2
                        run, prev = 1, v
        for y in range(size - 1):
            for x in range(size - 1):
                if mod[y][x] == mod[y][x + 1] == mod[y + 1][x] == mod[y + 1][x + 1]:
                    p += 3
        dark = sum(map(sum, mod))
        return p + abs(dark * 20 - size * size * 10) // (size * size) * 10
    best = None
    for m in range(8):
        apply(m); format_bits(m)
        sc = penalty()
        if best is None or sc < best[0]:
            best = (sc, m)
        apply(m)  # undo (XOR)
    apply(best[1]); format_bits(best[1])
    return mod


def qr_svg(text):
    m = qr_matrix(text)
    n = len(m) + 8
    path = "".join(f"M{x + 4} {y + 4}h1v1h-1z" for y, row in enumerate(m) for x, v in enumerate(row) if v)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" shape-rendering="crispEdges" role="img" '
            f'aria-label="QR"><rect width="{n}" height="{n}" fill="#fff"/><path d="{path}" fill="#000"/></svg>')


# ---------------------------------------------------------------- HTTP
LOOPBACK = ("127.0.0.1", "::1", "::ffff:127.0.0.1")
LOGIN_FILE = os.path.join(HERE, "web", "login.html")
AUTH_PUBLIC = ("/api/auth/login", "/api/auth/setup", "/api/auth/state")


def frame_ancestors(host):
    """CSP frame-ancestors value for a request's Host header."""
    name = re.sub(r":\d+$", "", host.strip().lower())
    if not FRAME_SAME_HOST or not re.fullmatch(r"[a-z0-9.-]+|\[[0-9a-f:]+\]", name):
        return "'none'"
    return f"'self' http://{name}:* https://{name}:*"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def _local(self):
        return self.client_address[0] in LOOPBACK

    def _admin(self):
        """May manage drives, sign-ins and shares: the Mac user (loopback), or in Docker anyone past the token."""
        return self._local() or C.CONTAINER

    def _host_ok(self):
        h = self.headers.get("Host", "")
        if h in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
            return True
        if C.CONTAINER:  # reached through the host's name, IP, a reverse proxy...: the access token protects it
            return True
        if not C.settings()["lanAccess"]:
            return False
        host, ips = lan_names()
        return h in {f"{host}.local:{PORT}", f"{host.lower()}.local:{PORT}"} | {f"{i}:{PORT}" for i in ips}

    def _cookie(self, name):
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == name:
                return v
        return ""

    def _user(self):
        """Username of a signed-in session (cookie), else None."""
        return auth.session_user(self._cookie(auth.COOKIE))

    def _secure(self):
        return self.headers.get("X-Forwarded-Proto", "").lower() == "https"

    def _auth_mode(self):
        """What the sign-in page shows: setup (no account yet; Docker), login, or mac (account made on the Mac)."""
        if auth.exists():
            return "login"
        return "setup" if C.CONTAINER else "mac"

    def _login_page(self):
        s = C.settings()
        page = open(LOGIN_FILE).read().replace("__TOKEN__", TOKEN).replace("__LANG__", s["language"]) \
            .replace("__THEME__", s["theme"]).replace("__MODE__", self._auth_mode()) \
            .replace("__MINPW__", str(auth.MIN_PASSWORD)).replace("__VERSION__", version()).replace("__MSGS__", MSGS_JS)
        return self._send(401, page, "text/html; charset=utf-8",
                          {"Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                                      "script-src 'self' 'unsafe-inline'; frame-ancestors "
                                                      + frame_ancestors(self.headers.get("Host", ""))})

    def _lan_token_ok(self):
        tok = lan_token()
        if not tok:
            return False
        got = self.headers.get("X-DP-Lan", "") or self._cookie("dp_lan")
        return bool(got) and secrets.compare_digest(got, tok)

    def _guard(self, public=False):
        """DNS-rebinding guard (Host) for everyone; clients from elsewhere need a signed-in session or the token.
        public: the sign-in endpoints, reachable before signing in."""
        if not self._host_ok():
            self.send_error(403); return False
        if self._local():
            return True
        if not lan_on():
            self.send_error(403); return False
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query).get("t", [""])[0]
        tok = lan_token()
        if q and tok and secrets.compare_digest(q, tok):  # QR code / recovery link: remember the device
            self.send_response(302)
            self.send_header("Set-Cookie", f"dp_lan={tok}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict")
            self.send_header("Location", "/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False
        if public or self._lan_token_ok() or self._user():
            return True
        if u.path.startswith("/api/"):
            self._send(401, {"error": "sign in first", "code": "login"})
            return False
        self._login_page()
        return False

    def _icon(self):
        if self.path == "/icon.png":
            f = next((p for p in ICON_FILES if os.path.exists(p)), None)
            ctype = "image/png"
        else:
            f = next((p for p in LOGO_FILES if os.path.exists(p)), None)
            ctype = "image/svg+xml"
        if not f:
            return self.send_error(404)
        return self._send(200, open(f, "rb").read(), ctype, {"Cache-Control": "max-age=86400"})

    def _send(self, code, body, ctype="application/json", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body)
        body = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if not FRAME_SAME_HOST:  # X-Frame-Options cannot say "same host, any port"; the pages' CSP does
            self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/icon.png", "/logo.svg", "/favicon.svg", "/favicon.ico"):  # public artwork, e.g. for the
            return self._icon()                                                       # CasaOS dashboard tile
        if not self._guard(public=urllib.parse.urlparse(self.path).path in AUTH_PUBLIC):
            return
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        path = u.path
        if path == "/api/auth/state":
            return self._send(200, self._auth_state())
        if path == "/api/status":
            return self._send(200, SNAP["status"] or {"loading": True})
        if path == "/api/missing":  # one page of the missing files of an offline item
            page = q.get("page", ["0"])[0]
            return self._send(200, missing_page(q.get("key", [""])[0], int(page) if page.isdigit() else 0))
        if path == "/api/drives":
            snap = SNAP["status"] or {}
            return self._send(200, {"drives": snap.get("drives") or [drive_record(d, C.state(), mounts_table()) for d in C.drives(False)]})
        if path == "/api/browse":
            key = q.get("path", [""])[0]
            if not key:
                return self._send(200, browse_drives())
            try:
                return self._send(200, browse_key(key, fresh=q.get("fresh") == ["1"]))
            except LookupError:
                return self._send(404, {"error": C.msg("notFound"), "code": "notFound"})
            except Exception as e:
                return self._send(502, {"error": str(e)[:300], "code": "listFailed"})
        if path == "/api/health":
            return self._send(200, {"drives": health()})
        if path == "/api/jobs":
            return self._send(200, {"jobs": ops.jobs(q.get("kind", [None])[0])})
        if path == "/api/job":
            j = ops.job(q.get("id", [""])[0])
            return self._send(200, ops.public(j)) if j else self._send(404, {"error": C.msg("noJob")})
        if path == "/api/analyze":
            try:
                key = q.get("path", [""])[0]
                if q.get("fresh") == ["1"]:
                    STATS_NOW.set()  # measure the local cache again too
                return self._send(200, analyze(key) if key else analyze_all())
            except LookupError:
                return self._send(404, {"error": C.msg("notFound"), "code": "notFound"})
            except Exception as e:
                return self._send(502, {"error": str(e)[:300]})
        if path == "/api/scan":
            did, where = q.get("drive", [""])[0], q.get("where", [""])[0]
            if not did:
                return self._send(200, report_all(where=where) | {"job": None, "diskReady": all(d["id"] in DISK for d in C.drives()), "running": [ops.public(j) for j in ops.SCAN.values() if j["status"] == "running"]})
            run = ops.SCAN.get(did)
            return self._send(200, ops.report(did, where=where, disk=DISK.get(did)) | {"diskReady": did in DISK, "job": ops.public(run) if run else None})
        if path == "/api/organize":
            return self._send(200, organize.plan() | {"running": [ops.public(j) for j in ops.SCAN.values() if j["status"] == "running"]})
        if path == "/api/dupes":
            return self._send(200, ops.duplicates(50, q.get("q", [""])[0], int(q.get("page", ["0"])[0] or 0), q.get("only", [""])[0]) | {"running": [ops.public(j) for j in ops.SCAN.values() if j["status"] == "running"]})
        if path == "/api/search":
            qq = q.get("q", [""])[0].strip()
            if len(qq) < 2:
                return self._send(200, {"items": [], "total": 0})
            with BROWSE_LOCK:
                cache = dict(BROWSE_CACHE)
            items, total = ops.search_cached(qq, cache)
            return self._send(200, {"items": items, "total": total})
        if path == "/api/serves":
            return self._send(200, {"serves": serves.public(hosts=lan_names()), "lan": bool(C.settings()["lanAccess"])})
        if path == "/api/syncjobs":
            jid = q.get("id", [""])[0]
            if jid:
                return self._send(200, {"job": syncjobs.public(syncjobs.get(jid)), "history": syncjobs.history(jid, 30)})
            return self._send(200, {"jobs": [syncjobs.public(j) for j in syncjobs.load()]})
        if path == "/api/history":
            return self._send(200, history_query(q))
        if path == "/api/stats":
            return self._send(200, STATS.get(q.get("drive", [""])[0]) or {"loading": True})
        if path == "/api/remotes":
            try:
                return self._send(200, {"remotes": remotes(), "types": sorted(C.PROVIDERS),
                                        "builtinGoogle": bool(wizard.builtin_client("drive"))})
            except Exception as e:
                return self._send(502, {"error": str(e)[:200]})
        if path.startswith("/api/wizard/"):
            if not self._admin():
                return self._send(403, {"error": C.msg("localOnly")})
            try:
                if path == "/api/wizard/catalogue":
                    return self._send(200, wizard.catalogue() | {"remotes": [r for r in remotes() if not r["added"]],
                                                                 "mountBase": C.UNIFIED.replace(C.HOME, "~", 1)})
                if path == "/api/wizard/options":
                    return self._send(200, {"options": wizard.backend_options(q.get("type", [""])[0])})
                if path == "/api/wizard/auth":
                    return self._send(200, wizard.auth_status(q.get("id", [""])[0]))
            except LookupError as e:
                return self._send(404, {"error": str(e)})
            except Exception as e:
                return self._send(502, {"error": str(e)[:300]})
        m = re.match(r"^/providers/([a-z0-9]+)\.svg$", path)
        if m:
            f = os.path.join(PROVIDER_DIR, m.group(1) + ".svg")
            if os.path.exists(f):
                return self._send(200, open(f, "rb").read(), "image/svg+xml", {"Cache-Control": "max-age=86400"})
        if path == "/api/lan":
            if C.CONTAINER:  # the token is in the container log; never echo it to the page
                return self._send(200, lan_status())
            s = C.settings()
            if not s["lanAccess"] or not s.get("lanToken"):
                return self._send(200, lan_status())
            url = lan_url()
            return self._send(200, lan_status() | {"url": url, "qr": qr_svg(url)})
        if path == "/api/organize/files":
            return self._send(200, organize.files_of(q.get("what", ["old"])[0]))
        if path == "/api/preview":
            try:
                return self._send(200, preview_text(q.get("path", [""])[0]))
            except (OSError, subprocess.SubprocessError, UnicodeError):
                return self._send(200, {})
        if path in ("/api/thumb", "/api/preview.png"):
            try:
                key = q.get("path", [""])[0]
                png = thumbnail(key) if path == "/api/thumb" else preview_png(key, q.get("big") == ["1"], q.get("auto") == ["1"])
            except Exception:
                png = None
            if not png:
                return self._send(404, {"error": C.msg("noThumb")})
            return self._send(200, png, "image/png", {"Cache-Control": "private, max-age=86400"})
        if path in ("/", "/index.html"):
            s = C.settings()
            page = open(PAGE_FILE).read().replace("__TOKEN__", TOKEN).replace("__LANG__", s["language"]) \
                .replace("__MSGS__", MSGS_JS) \
                .replace("__LOCAL__", "true" if self._admin() else "false").replace("__THEME__", s["theme"]) \
                .replace("__REVEAL__", "true" if self._local() and C.MAC else "false").replace("__PLATFORM__", C.PLATFORM) \
                .replace("__AUTH__", json.dumps(self._auth_state()).replace("<", "\\u003c"))
            return self._send(200, page, "text/html; charset=utf-8",
                              {"Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                                          "script-src 'self' 'unsafe-inline'; frame-ancestors "
                                                      + frame_ancestors(self.headers.get("Host", ""))})
        self.send_error(404)

    def _auth_state(self):
        a = auth.account() if auth.exists() else None
        user = None if self._local() else self._user()
        return {"account": a["user"] if a else None, "user": user, "session": bool(user), "local": self._local(),
                "container": C.CONTAINER, "token": not self._local() and not user and self._lan_token_ok(),
                "minPassword": auth.MIN_PASSWORD}

    def _auth_post(self, path, body):
        ip = self.client_address[0]
        if path == "/api/auth/login":
            user = auth.login(str(body.get("user", "")), str(body.get("password", "")), ip)
            sid = auth.new_session(user)
            return self._send(200, {"ok": True, "user": user}, extra={"Set-Cookie": auth.cookie_header(sid, self._secure())})
        if path == "/api/auth/setup":
            if not (C.CONTAINER or self._local()):   # Mac: only the Mac's own browser creates the account
                return self._send(403, {"error": C.msg("setupOnMac"), "msg": "setupOnMac"})
            user = auth.setup(body.get("user"), body.get("password"), body.get("password2"))
            if self._local():
                return self._send(200, {"ok": True, "user": user})
            sid = auth.new_session(user)
            return self._send(200, {"ok": True, "user": user}, extra={"Set-Cookie": auth.cookie_header(sid, self._secure())})
        if path == "/api/auth/logout":
            auth.end_session(self._cookie(auth.COOKIE))
            self.send_response(200)
            for c in (auth.clear_cookie_header(), "dp_lan=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict"):
                self.send_header("Set-Cookie", c)
            self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", "11")
            self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(b'{"ok":true}')
            return
        if path == "/api/auth/password":
            if not (self._local() or self._user()):
                return self._send(403, {"error": C.msg("localOnly")})
            auth.change_password(body.get("current"), body.get("password"), body.get("password2"),
                                 keep_sid=self._cookie(auth.COOKIE))
            return self._send(200, {"ok": True})
        return self.send_error(404)

    def do_POST(self):
        path0 = urllib.parse.urlparse(self.path).path
        if not self._guard(public=path0 in AUTH_PUBLIC):
            return
        # CSRF: same-origin fetch with the per-process token only
        origin = self.headers.get("Origin")
        if (origin not in (None, f"http://{self.headers.get('Host', '')}")) or self.headers.get("X-DP-Token") != TOKEN:
            return self._send(403, {"error": "forbidden"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0) or b"{}")
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            return self._send(400, {"error": C.msg("badJson")})
        path = urllib.parse.urlparse(self.path).path
        try:
            if path.startswith("/api/auth/"):
                return self._auth_post(path, body)
            return self.post(path, body)
        except (LookupError, ValueError) as e:
            return self._send(400, {"error": str(e)[:300]} | keyed(e))
        except Exception as e:
            return self._send(500, {"error": str(e)[:300]} | keyed(e))

    def post(self, path, body):
        if path in ("/api/pin", "/api/unpin", "/api/reveal", "/api/weburl"):
            op = path.rsplit("/", 1)[1]
            key = str(body.get("key", ""))
            pins = C.lines(C.PINS)
            if op == "unpin" and key in pins and C.split_key(key)[0] is None:
                C.remove_line(C.PINS, key); C.remove_line(C.PENDING, key)  # pin of a removed drive
                return self._send(200, {"ok": True})
            d, rel = C.split_key(key)
            if d is None:
                return self._send(404, {"error": C.msg("notFound")})
            if op == "unpin":
                with SCANS_LOCK:
                    stale = not (SCANS.get(key) or {"exists": True})["exists"]
                if stale:  # moved/deleted in the cloud: just drop it from the list
                    C.remove_line(C.PINS, key); C.remove_line(C.PENDING, key)
                    return self._send(200, {"ok": True})
                C.unpin_key(key)  # shown right away; the queue frees the cache
                enqueue("unpin", key)
                return self._send(200, {"ok": True})
            if op == "pin":
                if d.get("onlineOnly"):
                    return self._send(400, {"error": C.msg("onlineOnly"), "code": "onlineOnly"})
                if not rel:
                    return self._send(400, {"error": C.msg("wholeDrive"), "code": "wholeDrive"})
                C.pin_key(key); C.add_line(C.PENDING, key)  # shown as queued right away
                enqueue("pin", key)
                return self._send(200, {"ok": True})
            if op == "reveal":
                if not self._local() or not C.MAC:
                    return self._send(400, {"error": C.msg("finderMacOnly")})
                target = os.path.join(C.mount_path(d), rel)
                subprocess.Popen(["open", target] if (body.get("isDir") or not rel) else ["open", "-R", target])
                return self._send(200, {"ok": True})
            if op == "weburl":  # the browser opens it (works from a phone too)
                if not online(d):
                    url = C.web_url(d, rel) if d.get("provider") == "dropbox" else ""
                else:
                    url = C.web_url(d, rel, cli.file_id(d, rel) if rel and d.get("provider") in ("drive", "onedrive") else "")
                return self._send(200, {"url": url})
        if path == "/api/free":  # delete the cached copies of items that are not offline; nothing changes in the cloud
            keys = [str(k) for k in body.get("keys") or []][:5000]
            items = [C.split_key(k) for k in keys]
            if not items or any(d is None or not rel for d, rel in items):
                return self._send(404, {"error": C.msg("notFound")})
            if any(not online(d) for d, _ in items):  # these copies are all the user can open right now
                return self._send(409, {"error": C.msg("driveOffline"), "code": "offline"})
            opened = C.rclone_open_files()
            freed = sum(cli.evict(d, rel, opened) for d, rel in items)
            C.log(f"cached copies removed: {', '.join(keys[:3])}{' …' if len(keys) > 3 else ''} ({freed / 1e9:.2f} GB freed)")
            STATS_NOW.set()  # measure the local cache again
            return self._send(200, {"freed": freed})
        if path == "/api/publiclink":
            d, rel = C.split_key(str(body.get("key", "")))
            if d is None or not rel:
                return self._send(404, {"error": C.msg("notFound")})
            if not online(d):
                return self._send(409, {"error": C.msg("driveOffline"), "code": "offline"})
            if features(d).get("publicLink") is False:
                return self._send(400, {"error": C.msg("notSupported"), "code": "unsupported", "provider": C.provider(d)["name"]})
            try:
                url = C.rc("operations/publiclink", timeout=60, fs=d["remote"], remote=rel).get("url", "")
            except RuntimeError as e:
                if re.search(r"not (implemented|supported)|doesn't support", str(e), re.I):
                    return self._send(400, {"error": str(e)[:200], "code": "unsupported", "provider": C.provider(d)["name"]})
                if re.search(r"not permitted|scope|permission|forbidden|insufficient", str(e), re.I):
                    return self._send(400, {"error": str(e)[:300], "code": "denied", "provider": C.provider(d)["name"]})
                raise
            return self._send(200, {"url": url})
        if path == "/api/organize/apply":
            try:
                return self._send(200, {"ok": True, "job": organize.apply([str(i) for i in body.get("ids") or []][:5000], body.get("confirmFiles"), choice_of(body))})
            except PermissionError as e:
                return self._send(400, {"error": str(e), "code": "overCap"} | keyed(e))
        if path == "/api/dupes/ignore":
            ops.ignore_duplicates(str(body.get("id", ""))[:40], body.get("on", True) is not False)
            return self._send(200, {"ok": True})
        if path == "/api/organize/undo":
            return self._send(200, {"ok": True, "job": organize.undo()})
        if path == "/api/organize/ai":
            return self._send(200, {"ok": True, "job": organize.ai_suggest(str(body.get("drive", "")))})
        if path == "/api/jobs/cancel":
            ops.cancel(str(body.get("id", "")))
            return self._send(200, {"ok": True})
        if path in ("/api/ops/preview", "/api/ops/copy", "/api/ops/move", "/api/ops/delete"):
            items = [str(k) for k in body.get("items") or []][:1001]
            op = path.rsplit("/", 1)[1]
            try:
                if op == "preview":
                    return self._send(200, ops.preview(items))
                if op == "delete":
                    return self._send(200, {"ok": True, "job": ops.delete(items, body.get("confirmFiles"))})
                return self._send(200, {"ok": True, "job": ops.transfer(op, items, str(body.get("dest", "")), body.get("confirmFiles"))})
            except PermissionError as e:
                return self._send(400, {"error": str(e), "code": "overCap"} | keyed(e))
            except FileExistsError as e:
                return self._send(400, {"error": str(e), "code": "exists"} | keyed(e))
        if path in ("/api/serves/create", "/api/serves/password", "/api/serves/stop"):
            if not self._admin():  # the password is shown once: only on the Mac itself (or a Docker token holder)
                return self._send(403, {"error": C.msg("localOnly")})
            if path == "/api/serves/stop":
                serves.remove(str(body.get("id", "")))
                return self._send(200, {"ok": True})
            if path == "/api/serves/create":
                sv, pw = serves.create(str(body.get("key", "")), body.get("readOnly", True) is not False)
            else:
                sv, pw = serves.new_password(str(body.get("id", "")))
            # the only reply that carries the password; it is not stored anywhere but the Keychain
            return self._send(200, {"ok": True, "serve": serves.public([sv], lan_names())[0], "password": pw})
        if path == "/api/syncjobs/save":
            return self._send(200, {"ok": True, "job": syncjobs.public(syncjobs.upsert(body))})
        if path == "/api/syncjobs/delete":
            syncjobs.remove(str(body.get("id", "")))
            return self._send(200, {"ok": True})
        if path == "/api/syncjobs/run":
            return self._send(200, {"ok": True, "job": run_sync_job(str(body.get("id", "")), bool(body.get("dry")))})
        if path == "/api/compare":
            return self._send(200, {"ok": True, "job": ops.compare(str(body.get("a", "")), str(body.get("b", "")))})
        if path == "/api/scan":
            return self._send(200, {"ok": True, "job": ops.scan(str(body.get("drive", "")), str(body.get("root", "")))})
        if path == "/api/search":
            return self._send(200, {"ok": True, "job": ops.search_live(str(body.get("q", "")))})
        if path == "/api/pause":
            paused = bool(body.get("paused"))
            s = C.settings(); s["transfersPaused"] = paused
            C.write_json(C.SETTINGS_FILE, s)
            rate = C.PAUSE_RATE if paused else (s["bwLimit"] or "off")
            try:
                C.rc("core/bwlimit", timeout=5, rate=rate)
            except Exception as e:
                return self._send(200, {"ok": True, "paused": paused, "applied": False, "error": str(e)[:200]})
            return self._send(200, {"ok": True, "paused": paused, "applied": True})
        if path == "/api/retry":
            key = str(body.get("key", ""))
            if key not in C.lines(C.PINS) or C.split_key(key)[0] is None:
                return self._send(404, {"error": C.msg("notPinned")})
            threading.Thread(target=retry_pin, args=(key,), daemon=True).start()
            return self._send(200, {"ok": True})
        if path == "/api/missing":  # per-file actions on the missing files of one offline item
            key, op = str(body.get("key", "")), str(body.get("op", ""))
            if key not in C.lines(C.PINS) or C.split_key(key)[0] is None:
                return self._send(404, {"error": C.msg("notPinned")})
            paths = list(missing_of(key)) if body.get("all") else [str(x) for x in body.get("paths") or []][:1000]
            if op in ("ignore", "unignore", "clearIgnored"):
                n = set_ignored(key, add=paths if op == "ignore" else (), remove=paths if op == "unignore" else (),
                                clear=op == "clearIgnored")
                refresh_snapshot()
                return self._send(200, {"ok": True, "ignored": n})
            if op in ("download", "drop"):
                if not online(C.split_key(key)[0]):
                    return self._send(409, {"error": C.msg("driveOffline"), "code": "offline"})
                threading.Thread(target=redownload, args=(key, paths, op == "drop"), daemon=True).start()
                return self._send(200, {"ok": True})
            return self._send(400, {"error": C.msg("unknownAction")})
        if path == "/api/refresh":  # re-read a folder listing from the provider
            d, rel = C.split_key(str(body.get("key", "")))
            if d is None:
                return self._send(404, {"error": C.msg("notFound")})
            enqueue("refresh", C.key_of(d, rel))
            return self._send(200, {"ok": True})
        if path == "/api/settings":
            body.pop("lanToken", None)
            before = C.settings()
            s = C.save_settings(body)
            if s["dailyHour"] != before["dailyHour"] or s["dailyMinute"] != before["dailyMinute"]:
                apply_daily_time(s)
            if s["lanAccess"] != before["lanAccess"] or (s["lanAccess"] and not s.get("lanToken")):
                lan_sync()
            s = C.settings(); s.pop("lanToken", None)
            return self._send(200, s)
        if path == "/api/lan/rotate":
            if not self._local() or C.CONTAINER:  # Docker: the token comes from DRIVEPINNER_TOKEN / <config>/web-token
                return self._send(403, {"error": C.msg("localOnly")})
            set_lan_token()
            return self._send(200, {"ok": True})
        if path == "/api/bwlimit":
            rate = str(body.get("rate", "")).strip() or "off"
            if not C.STRINGS["bwLimit"].match(rate):
                return self._send(400, {"error": C.msg("badRate")})
            C.save_settings({"bwLimit": "" if rate.lower() == "off" else rate})
            if C.settings()["transfersPaused"]:  # keep the pause; the new limit applies on Resume
                return self._send(200, {"ok": True, "applied": False, "paused": True})
            try:
                r = C.rc("core/bwlimit", timeout=5, rate=rate)
            except Exception as e:
                return self._send(200, {"ok": True, "applied": False, "error": str(e)[:200]})
            return self._send(200, {"ok": True, "applied": True, "rate": r.get("rate", rate)})
        if path == "/api/errors/ignore":  # {id, mode: once|similar|none}
            k, mode = str(body.get("id", ""))[:120], str(body.get("mode", ""))
            if not k or mode not in ("once", "similar", "none"):
                return self._send(400, {"error": C.msg("badRequest")})
            with IGNORED_LOCK:
                ign = C.read_json(ISSUES_IGNORED_FILE, {})
                once, pats = dict(ign.get("once") or {}), [p for p in ign.get("patterns") or [] if p != k]
                once.pop(k, None)
                if mode == "once":
                    once[k] = str(body.get("last", "")) or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                elif mode == "similar":
                    pats.append(k)
                C.write_json(ISSUES_IGNORED_FILE, {"once": dict(list(once.items())[-500:]), "patterns": pats[-200:]})
            refresh_snapshot()
            return self._send(200, {"ok": True})
        if path == "/api/errors/clear":
            s = C.settings(); s["errorsClearedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
            C.write_json(C.SETTINGS_FILE, s)
            refresh_snapshot()
            return self._send(200, {"ok": True})
        if path == "/api/restart":
            ok = restart_service()
            return self._send(200 if ok else 500, {"ok": ok, "error": "" if ok else C.msg("serviceNotLoaded", label=SERVICE_LABEL)})
        if path in ("/api/service/start", "/api/service/stop"):
            ok = svccontrol.start_service() if path.endswith("/start") else svccontrol.stop_service()
            return self._send(200 if ok else 500, {"ok": ok, "error": "" if ok else C.msg("serviceControlFailed")})
        if path.startswith("/api/wizard/"):
            if not self._admin():
                return self._send(403, {"error": C.msg("localOnly")})
            op = path.rsplit("/", 1)[1]
            if op == "auth":  # remote: the browser is not on this machine, so the provider's redirect to
                # localhost:53682 fails there; the page then asks for that address (wizard.forward)
                return self._send(200, {"ok": True, "id": wizard.start_auth(str(body.get("type", "")), str(body.get("email", "")),
                                                                         body.get("pick", True) is not False,
                                                                         remote=not self._local(),
                                                                         client_id=str(body.get("clientId", "")),
                                                                         client_secret=str(body.get("clientSecret", "")))})
            if op == "forward":
                try:
                    return self._send(200, wizard.forward(str(body.get("id", "")), str(body.get("url", ""))))
                except ValueError as e:
                    return self._send(400, {"error": str(e)[:300]} | keyed(e))
            if op == "cancel":
                wizard.cancel(str(body.get("id", "")))
                wizard.discard(str(body.get("remote", "")))
                return self._send(200, {"ok": True})
            try:
                if op == "create":
                    return self._send(200, wizard.create(body))
                if op == "answer":
                    return self._send(200, wizard.answer(body))
                if op == "reclient":  # Drives page: own / built-in Google client for an existing drive, then reconnect it
                    r = wizard.reclient(body)
                    for d in C.drives(False):
                        if d["remote"].split(":")[0] == r["remote"] and d["id"] not in C.lines(C.REMOUNT):
                            C.add_line(C.REMOUNT, d["id"])
                    return self._send(200, r)
            except ValueError as e:  # the page explains the code; the raw text goes under "Technical details"
                return self._send(400, {"error": str(e)[:600], "code": wizard.error_code(str(e))})
        if path.startswith("/api/drives/"):
            if not self._admin():
                return self._send(403, {"error": C.msg("localOnly")})
            op = path.rsplit("/", 1)[1]
            if op == "add":
                return self._send(200, {"ok": True, "drive": add_drive(body)})
            if op == "crypt":
                return self._send(200, {"ok": True, "drive": add_crypt(body)})
            if op == "remove":
                if not C.drive(str(body.get("id", ""))):
                    return self._send(404, {"error": C.msg("unknownDrive")})
                forget_drive(str(body["id"]))
                return self._send(200, {"ok": True})
            if op == "update":
                return self._send(200, {"ok": True, "drive": update_drive(body)})
            if op == "remount":
                did = str(body.get("id", ""))
                if not C.drive(did):
                    return self._send(404, {"error": C.msg("unknownDrive")})
                C.add_line(C.REMOUNT, did)
                return self._send(200, {"ok": True})
        self.send_error(404)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    _load_hist_seen()
    workers = [poller, watch_issues, scan_worker, stats_worker, dirsize_worker, about_worker, analyze_worker]
    if not ISOLATED and C.MAC:
        workers.append(watchdog)
    for target in workers:
        threading.Thread(target=target, daemon=True).start()
    lan_sync()
    if C.CONTAINER:
        access_token()  # create it before the first request (the supervisor prints the login link)
    ThreadingHTTPServer(("0.0.0.0" if C.CONTAINER else "127.0.0.1", PORT), Handler).serve_forever()
