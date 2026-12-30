"""drivepinner — command line for DrivePinner (also run by launchd and the Finder extension queue).

Paths are absolute paths inside a drive folder (e.g. ~/GoogleDrive/Docs) or keys "<drive>:<path>" (gdrive:Docs).
rclone has no real pinning: a pinned path is read once into the VFS cache and re-read daily, so it survives the
cache's LRU eviction and stays available offline (see service.py for the offline view).

  drivepinner start | stop | restart        start, stop or restart the DrivePinner service
  drivepinner pin <path>...                 add to offline list and download now
  drivepinner unpin <path>...               make online-only (inside an offline folder: an exception), drop cached copies
  drivepinner status [<path>...]            service/drives (no path) or cached files / total files
  drivepinner list                          offline items
  drivepinner warm                          re-read offline items (unchanged cached files are not re-downloaded)
  drivepinner keep-recent <days> <path>...  download files modified within <days>
  drivepinner daily                         warm + clean + prune + keep-recent 30 for the recent list
  drivepinner refresh [<path>]              re-read folder listings from the provider
  drivepinner open|link <path>              open in the provider's website / copy its link
  drivepinner drives                        configured drives and their state
  drivepinner add-drive <remote:> [name] [mount] [--online-only]   add an rclone remote as a drive
  drivepinner remove-drive <id>             stop mounting a drive (nothing is deleted)
  drivepinner clean                         delete Finder ._* / .DS_Store files uploaded in the last day
  drivepinner prune [--dry]                 drop cached copies of files deleted/trashed on the provider
  drivepinner selfcheck [delay]             verify mounts, agents, Finder extension, web UI
  drivepinner queue                         process Finder / web requests (launchd)
  drivepinner sync-due                      run the sync jobs whose schedule is due (launchd, every 5 minutes)
  drivepinner migrate                       import GDPin pins, settings, history and cache
  drivepinner set-google-client <id> <secret>  use this Google OAuth "Desktop app" client for new Google drives
                                            (written to the config dir, 0600; empty values "" "" remove it)
  drivepinner reset-account                 forget the web UI account and sessions (next visit: create one)
"""
import datetime, json, os, re, shutil, signal, subprocess, sys, threading, time, unicodedata, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C


def to_key(arg):
    """Absolute path or key -> (drive, rel) or (None, None)."""
    if ":" in arg and not arg.startswith("/") and not arg.startswith("~"):
        return C.split_key(arg)
    return C.resolve(arg)


def keys(args):
    for a in args:
        d, rel = to_key(a)
        if d is None:
            print(f"drivepinner: {a} is not inside a DrivePinner drive", file=sys.stderr)
            continue
        yield d, rel


def online(d):
    return C.state().get(d["id"], {}).get("mode") == "online"


def fetch(d, rel, find_args=()):
    """Read every file so rclone stores it in the VFS cache (unchanged cached files are not re-downloaded)."""
    key = C.key_of(d, rel)
    if not online(d):
        C.log(f"fetch skipped (drive offline): {key}")
        return False
    target = os.path.join(C.mount_path(d), rel)
    par = str(C.settings()["parallelDownloads"])
    find = subprocess.run(["find", target, "-type", "f", *find_args, "-print0"], stdout=subprocess.PIPE)
    # only read what is missing: re-reading complete cache copies pushed the whole pin set (tens of GB) through
    # the NFS mount every day and kept go-nfsv4 + rclone busy for hours
    mount, pins, ex = C.mount_path(d), C.lines(C.PINS), C.lines(C.EXCLUDES)
    files = [os.fsdecode(p) for p in find.stdout.split(b"\0") if p]
    todo = uncached(d, [p for p in files if C.offline(C.key_of(d, os.path.relpath(p, mount)), pins, ex)])
    if todo:  # shown as downloading only when something is: the daily check of a complete pin is not a download
        C.add_line(C.ACTIVE, key)
    try:
        # FUSE mount serves requests in parallel, so several readers do not block Finder
        rc = subprocess.run(["xargs", "-0", "-n", "32", "-P", par, "nice", "-n", "10", "cat"],
                            input=os.fsencode("\0".join(todo)), stdout=subprocess.DEVNULL).returncode if todo else 0
        ok = rc == 0 and find.returncode == 0
    finally:
        C.remove_line(C.ACTIVE, key)
    if not ok:
        C.log(f"ERROR download failed under {key}")
        C.notify(C.tr("Offline download incomplete", "Offline indirme tamamlanamadı"),
                 C.tr(f"{key} — details and Retry: DrivePinner > Offline", f"{key} — ayrıntı ve Tekrar dene: DrivePinner > Offline"), "warning")  # the web UI retries by itself
    return ok


def uncached(d, paths):
    """Mount paths whose VFS cache copy is missing, partial or stale (size differs)."""
    mount, out = C.mount_path(d), []
    for p in paths:
        try:
            size = os.stat(p).st_size
        except OSError:
            continue  # gone since find listed it
        if C.local_state(d, os.path.relpath(p, mount), size)[0] != "ok":
            out.append(p)
    return out


def file_id(d, rel):
    parent, name = os.path.split(rel)
    items = C.rc("operations/list", timeout=60, fs=d["remote"], remote=parent, opt={"noMimeType": True, "noModTime": True})
    return next((e.get("ID", "") for e in items.get("list", []) if e["Name"] == name), "")


def open_or_link(op, d, rel):
    url = C.web_url(d, rel, file_id(d, rel) if d.get("provider") in ("drive", "onedrive") else "")
    if not url:
        try:  # providers without a web UI link: a public link if the backend supports it
            url = C.rc("operations/publiclink", timeout=60, fs=d["remote"], remote=rel).get("url", "")
        except Exception:
            url = ""
    if not url:
        C.notify(C.tr("No web link for this item", "Bu öğe için web bağlantısı yok"), os.path.basename(rel), "error")
        return
    if not C.MAC:  # no desktop here (Docker/Linux): print it; the web UI opens links in the browser itself
        print(url)
        return
    if op == "open":
        subprocess.run(["open", url])
    else:
        subprocess.run(["pbcopy"], input=url.encode())
        C.notify(C.tr("Link copied", "Bağlantı kopyalandı"), os.path.basename(rel) or d["name"])


def pin_allowed(d):
    if d.get("onlineOnly"):
        C.notify(C.tr(f"{d['name']} is online-only", f"{d['name']} yalnız çevrimiçi"),
                 C.tr("Offline copies are turned off for this drive.", "Bu sürücüde offline kopya kapalı."), "error")
        return False
    return True


def pin(d, rel):
    if not pin_allowed(d):
        return
    key = C.key_of(d, rel)
    C.pin_key(key)
    if fetch(d, rel):
        C.log(f"pinned: {key}")


def evict(d, rel, opened=None):
    """Drop cached copies under rel now instead of waiting for `expire`. Offline files, unsaved local edits and files
    that are open right now stay. Returns disk bytes freed."""
    root, meta, freed = C.cache_dir(d), C.meta_dir(d), 0
    pins, ex, opened = C.lines(C.PINS), C.lines(C.EXCLUDES), C.rclone_open_files() if opened is None else opened
    top = os.path.join(root, rel)
    files = [os.path.join(dp, f) for dp, _, fs in os.walk(top) for f in fs] if os.path.isdir(top) else \
        [top] if os.path.isfile(top) else []  # os.walk() yields nothing for a single file
    for full in files:
        p = os.path.relpath(full, root)
        try:
            if C.offline(C.key_of(d, p), pins, ex) or os.stat(full).st_ino in opened:
                continue
            if json.load(open(os.path.join(meta, p))).get("Dirty"):
                continue
        except (OSError, ValueError):
            pass
        for base in (root, meta):
            try:
                # a partly downloaded file is sparse: its size says nothing about the space it takes
                freed += min(os.path.getsize(full), C.disk_usage(full)) if base == root else 0
                os.remove(os.path.join(base, p))
            except OSError:
                pass
    return freed


def expire(d, hours, now=None):
    """Drop cached copies not opened for `hours` (the "Keep unused files" setting) unless they are offline. rclone's
    own CacheMaxAge cannot tell offline files apart: it dropped 22k pinned files a week after their last use and the
    daily warm downloaded them all again (DP-72). Unsaved local edits stay. Returns bytes freed.
    ponytail: runs once a day with `daily`, so unused files can stay up to a day longer than the setting."""
    root, meta, freed = C.cache_dir(d), C.meta_dir(d), 0
    pins, ex, limit = C.lines(C.PINS), C.lines(C.EXCLUDES), (now or time.time()) - hours * 3600
    for dp, _, fs in os.walk(meta):
        for f in fs:
            mp = os.path.join(dp, f)
            rel = os.path.relpath(mp, meta)
            if C.offline(C.key_of(d, rel), pins, ex):
                continue
            try:
                m = json.load(open(mp))
                at = datetime.datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", m["ATime"])).timestamp()
            except (OSError, ValueError, KeyError):
                continue
            if m.get("Dirty") or at > limit:
                continue
            cf = os.path.join(root, rel)
            try:
                freed += os.path.getsize(cf)
                os.remove(cf)
            except OSError:
                pass
            try:
                os.remove(mp)
            except OSError:
                pass
    return freed


def unpin(d, rel):
    key = C.key_of(d, rel)
    C.unpin_key(key)
    C.log(f"unpinned: {key} ({evict(d, rel) / 1e9:.2f} GB freed)")


def queue():
    """Two phases so several Finder/web requests show up at once: (1) apply every request to the offline list and
    the pending list immediately, (2) download pending items one by one, accepting new requests in between."""
    lock = threading.Lock()

    def intake():
        with lock:
            for name in sorted(os.listdir(C.QUEUE)):
                if not name.endswith(".req"):
                    continue
                p = os.path.join(C.QUEUE, name)
                try:
                    op, *paths = [l for l in open(p).read().splitlines() if l]
                except (OSError, ValueError):
                    op, paths = "", []
                try:
                    os.remove(p)
                except OSError:
                    pass
                C.log(f"request: {op} {', '.join(paths)}")
                for d, rel in keys(paths):
                    key = C.key_of(d, rel)
                    if op == "pin":
                        if pin_allowed(d):
                            C.pin_key(key); C.add_line(C.PENDING, key)
                    elif op == "unpin":
                        unpin(d, rel)
                    elif op in ("open", "link"):
                        try:
                            open_or_link(op, d, rel)
                        except Exception as e:
                            C.notify(C.tr("Could not get the link", "Bağlantı alınamadı"), f"{os.path.basename(rel)}: {e}", "error")
                    elif op == "refresh":
                        refresh(d, rel)

    intake()
    stop = threading.Event()

    def loop():
        while not stop.wait(2):
            intake()
    threading.Thread(target=loop, daemon=True).start()
    skipped = set()
    while True:
        pending = [k for k in C.lines(C.PENDING) if k not in skipped]
        if not pending:
            break
        key = pending[0]
        d, rel = C.split_key(key)
        if d is None:
            C.remove_line(C.PENDING, key); continue
        if not online(d):
            skipped.add(key)  # stays pending; the next queue run after reconnect downloads it
            continue
        if fetch(d, rel):
            C.log(f"pinned: {key}")
            C.notify(C.tr("Available offline", "Offline hazır"), os.path.basename(rel) or d["name"])
        C.remove_line(C.PENDING, key)
    stop.set()
    intake()


def refresh(d, rel=""):
    try:
        C.rc("vfs/refresh", timeout=120, fs=d["remote"], recursive="false", **({"dir": rel} if rel else {}))  # rclone wants strings here
        print(f"{d['id']}: folder listing refreshed")
    except Exception as e:
        print(f"{d['id']}: refresh failed: {e}", file=sys.stderr)


def status(d, rel):
    total = sum(len(f) for _, _, f in os.walk(os.path.join(C.mount_path(d), rel)))
    cached = sum(len(f) for _, _, f in os.walk(os.path.join(C.cache_dir(d), rel)))
    print(f"{C.key_of(d, rel)}  pinned={'yes' if C.key_of(d, rel) in C.lines(C.PINS) else 'no'}  cached={cached}/{total}")


def warm():
    for key in C.lines(C.PINS):
        d, rel = C.split_key(key)
        if d and not fetch(d, rel):
            print(f"warm failed: {key}", file=sys.stderr)
    C.log("warm done")


def clean():
    for d in C.drives():
        if online(d):
            subprocess.run([C.rclone_bin(), "delete", d["remote"], "--fast-list", "--max-age", "25h",
                            "--include", "._*", "--include", ".DS_Store", "-q"])
            # Office owner files older than a day, except in folders where Office has a document open. DP-73
            opened = C.office_open_files()
            if opened is not None:
                subprocess.run([C.rclone_bin(), "delete", d["remote"], "--fast-list", "--min-age", "24h",
                                *owner_excludes(d, opened), "--include", "~$*", "-q"])


def owner_excludes(d, opened):
    """rclone filter args that keep ~$ owner files in every folder where Office has a document open."""
    mount = os.path.realpath(C.mount_path(d))
    busy = sorted({os.path.relpath(os.path.dirname(p), mount) for p in opened if p.startswith(mount + "/")})
    esc = lambda r: re.sub(r"([\[\]*?{}\\])", r"\\\1", r)
    return [a for r in busy for a in ("--exclude", "/" + ("" if r == "." else esc(r) + "/") + "~$*")]


def unreadable_dirs(err):
    """Folders an `lsf -R` could not list ("ERROR : Personal Vault: error listing: ..."), or None when the failure is
    not limited to single folders. OneDrive's locked Personal Vault fails on every listing."""
    dirs = set()
    for l in err.splitlines():
        m = re.search(r"ERROR\s*:\s*(.*)$", l)
        if not m or re.match(r"Attempt \d+/\d+ failed", m.group(1)):
            continue
        d = re.match(r"(.+?): error listing: ", m.group(1))
        if not d:
            return None
        dirs.add(d.group(1))
    return dirs or None


def prune_candidates(cached, remote_files, keep):
    """Cached rel paths that no longer exist on the provider. Names are compared NFC (the FUSE-T mount and
    some providers hand back NFD), and anything in `keep` (pending uploads, just-written files) stays."""
    nf = lambda p: unicodedata.normalize("NFC", p)
    have = {nf(p) for p in remote_files}
    return [p for p in cached if nf(p) not in have and p not in keep]


def prune(dry=False):
    """Files deleted or trashed outside the mount (web, another device, rclone) keep their cache copy until
    CacheMaxAge/LRU evicts it, wasting disk and showing up in the offline view. Drop them now."""
    for d in C.drives():
        root, meta = C.cache_dir(d), C.meta_dir(d)
        if not os.path.isdir(root) or not online(d):
            continue
        cached, keep, now = [], set(), time.time()
        for dp, _, fs in os.walk(root):
            for f in fs:
                full = os.path.join(dp, f)
                p = os.path.relpath(full, root)
                cached.append(p)
                try:
                    if json.load(open(os.path.join(meta, p))).get("Dirty"):
                        keep.add(p)  # local edit not uploaded yet
                except (OSError, ValueError):
                    pass
                if now - os.path.getmtime(full) < 3600:
                    keep.add(p)  # just written: the provider listing may lag
        if not cached:
            continue
        r = subprocess.run([C.rclone_bin(), "lsf", "-R", "--files-only", "--fast-list", d["remote"]],
                           capture_output=True, text=True)
        locked = unreadable_dirs(r.stderr) if r.returncode else set()
        if locked is None or not r.stdout.strip():
            C.log(f"prune skipped ({d['id']}): provider listing failed")
            continue
        nfc = lambda p: unicodedata.normalize("NFC", p)
        keep |= {p for p in cached if any(nfc(p).startswith(nfc(x) + "/") for x in locked)}
        gone = prune_candidates(cached, r.stdout.splitlines(), keep)
        if len(gone) > max(1000, len(cached) // 2):  # ponytail: fail-safe against a partial listing
            C.log(f"ERROR prune aborted ({d['id']}): {len(gone)} of {len(cached)} cached files look deleted")
            continue
        freed = 0
        for p in gone:
            if dry:
                print(p); continue
            for base in (root, meta):
                f = os.path.join(base, p)
                try:
                    freed += os.path.getsize(f) if base == root else 0
                    os.remove(f)
                except OSError:
                    pass
        for base in (root, meta):  # folders left empty
            for dp, dn, fs in os.walk(base, topdown=False):
                if dp != base and not dn and not fs and not dry:
                    try: os.rmdir(dp)
                    except OSError: pass
        C.log(f"prune {d['id']}: {len(gone)} files{' (dry run)' if dry else ''}, {freed / 1e9:.2f} GB freed")
        print(f"prune {d['id']}: {len(gone)} files, {freed / 1e9:.2f} GB freed")


def daily():
    shutil.copy(C.PINS, C.PINS + ".bak") if os.path.exists(C.PINS) else None  # daily safety copy of the offline list
    for d in C.drives():  # before warm: what it frees is never offline, so warm does not fetch it again
        C.log(f"{d['id']}: {expire(d, C.settings()['cacheMaxAgeHours']) / 1e9:.2f} GB of unused files freed")
    warm(); clean(); prune()
    for key in C.lines(C.RECENT):
        d, rel = C.split_key(key)
        if d:
            fetch(d, rel, ("-mtime", "-30"))


def drives_cmd():
    st = C.state()
    for d in C.drives(False):
        s = st.get(d["id"], {})
        print(f"{d['id']:<12} {d['remote']:<20} {C.provider(d)['name']:<13} {s.get('mode', 'stopped'):<10} "
              f"{d['mount']}{'' if d.get('enabled', True) else '  (disabled)'}  {s.get('error', '')}")


def service_cmd():
    import svccontrol
    st = svccontrol.status()
    state = "stopping" if st["wanted"] == "stopped" and st["running"] else "stopped" if st["wanted"] == "stopped" else \
        "running" if st["running"] else "starting" if st["loaded"] else "not running"
    if C.MAC and not C.CONTAINER and not svccontrol.ISOLATED:
        print(f"service: {state}  (launchd: {'loaded' if st['loaded'] else 'not loaded'})")
    else:
        print(f"service: {state}")
    drives_cmd()


def add_drive(remote, name="", mount="", online_only=False):
    if not remote.endswith(":") and ":" not in remote:
        remote += ":"
    rname = remote.split(":")[0]
    out = subprocess.run([C.rclone_bin(), "config", "dump"], capture_output=True, text=True).stdout
    conf = json.loads(out or "{}").get(rname)
    if not conf:
        raise SystemExit(C.msg("remoteMissing", name=repr(rname)))
    ds = C.drives(False)
    did = rname if rname not in {d["id"] for d in ds} else f"{rname}{len(ds)}"
    prov = conf.get("type", "")
    name = name or C.PROVIDERS.get(prov, {}).get("name", rname)
    ds.append({"id": did, "remote": remote, "name": name, "provider": prov, "enabled": True,
               "onlineOnly": bool(online_only), "mount": mount or os.path.join(C.UNIFIED, name).replace(C.HOME, "~", 1)})
    C.save_drives(ds)
    link_unified()
    print(f"added {did}: {remote} -> {ds[-1]['mount']} (the service mounts it within a few seconds)")


def remove_drive(did):
    ds = C.drives(False)
    C.save_drives([d for d in ds if d["id"] != did])
    for f in (C.PINS, C.PENDING, C.RECENT):
        C.write_lines(f, [k for k in C.lines(f) if not k.startswith(did + ":")]) if os.path.exists(f) else None
    link_unified()
    purge_drive_data(did)
    print(f"removed {did} (offline copies and cloud data untouched)")


def purge_drive_data(did):
    """A removed drive leaves nothing behind in DrivePinner's own lists: transfer history rows, ignored files,
    scan/size/listing/quota caches and its scan index (a drive added later under the same id starts clean)."""
    mine = lambda k: k == did or str(k).startswith(did + ":")
    if os.path.exists(C.HISTORY):
        keep = []
        with open(C.HISTORY) as f:
            for l in f:
                try:
                    if json.loads(l).get("drive", "") == did:
                        continue
                except ValueError:
                    pass
                keep.append(l)
        tmp = f"{C.HISTORY}.{os.getpid()}.tmp"
        with open(tmp, "w") as f:
            f.writelines(keep)
        os.replace(tmp, C.HISTORY)
    web_cache = f"{C.CACHE_ROOT}/web"
    for path in (f"{C.CONF}/ignored.json", f"{web_cache}/scans.json", f"{web_cache}/dirsizes.json",
                 f"{web_cache}/browse.json", f"{web_cache}/about.json"):
        data = C.read_json(path, None)
        if isinstance(data, dict) and any(mine(k) for k in data):
            C.write_json(path, {k: v for k, v in data.items() if not mine(k)})
    safe = re.sub(r"[^\w.-]", "_", did)
    for path in (f"{web_cache}/index-{safe}.json", f"{C.CONF}/offline-{did}.txt"):
        try:
            os.remove(path)
        except OSError:
            pass


def link_unified():
    """~/DrivePinner shows every drive in one Finder folder: drives mounted elsewhere get a symlink here."""
    root = C.UNIFIED
    os.makedirs(root, exist_ok=True)
    want = {}
    for d in C.drives():
        mp = C.mount_path(d)
        if os.path.dirname(mp) != root:
            want[d["name"]] = mp
    for n in os.listdir(root):
        p = os.path.join(root, n)
        if os.path.islink(p) and want.get(n) != os.readlink(p):
            os.remove(p)
    for n, target in want.items():
        p = os.path.join(root, n)
        if not os.path.lexists(p):
            os.symlink(target, p)


def selfcheck(delay=0):
    time.sleep(delay)
    out, ok = [f"DrivePinner self-check {time.strftime('%F %T')}"], True
    import svccontrol
    stopped = not svccontrol.ISOLATED and svccontrol.wanted() == svccontrol.STOPPED
    st = C.state()
    if stopped:
        out.append("STOP service (stopped by the user)")
    else:
        for d in C.drives():
            s = st.get(d["id"], {})
            good = s.get("mode") in ("online", "offline")
            ok &= good
            out.append(f"{'OK  ' if good else 'FAIL'} {d['name']}: {s.get('mode', 'not running')} {s.get('error', '')}".rstrip())
    if C.MAC:  # Docker/Linux: core/supervisor.py runs and restarts the parts instead of launchd
        uid = os.getuid()
        for role in ("service", "web", "queue", "daily", "sync", "menubar"):
            if role == "service" and stopped:
                out.append("STOP agent service (stopped by the user)")
                continue
            good = subprocess.run(["launchctl", "print", f"gui/{uid}/{C.LABEL}.{role}"], capture_output=True).returncode == 0
            ok &= good
            out.append(f"{'OK  ' if good else 'FAIL'} agent {role}")
        good = subprocess.run(["pgrep", "-f", "DrivePinnerFinder.appex"], capture_output=True).returncode == 0
        ok &= good
        out.append(f"{'OK  ' if good else 'FAIL'} Finder extension")
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{C.WEB_PORT}/api/status", timeout=5)
        out.append(f"OK   web UI :{C.WEB_PORT}")
    except Exception:
        ok = False; out.append("FAIL web UI")
    out.append(f"     offline items: {len(C.lines(C.PINS))}")
    open(f"{C.LOGDIR}/selfcheck.txt", "w").write("\n".join(out) + "\n")
    if ok:
        C.notify(C.tr("Startup check", "Açılış kontrolü"), C.tr("Drives, Finder menu and web UI are ready", "Sürücüler, Finder menüsü ve panel hazır"))
    else:
        C.notify(C.tr("Startup check found a problem", "Açılış kontrolünde sorun"), f"{C.LOGDIR}/selfcheck.txt", "error")
    print("\n".join(out))


def migrate():
    """Import a GDPin install: pins, settings, history and the rclone cache (run while the services are stopped)."""
    old_conf, old_logs = f"{C.HOME}/.config/rclone", f"{C.HOME}/Library/Logs"
    if not C.drives(False):
        C.save_drives([{"id": "gdrive", "remote": "gdrive:", "name": "Google Drive", "provider": "drive",
                        "enabled": True, "mount": "~/GoogleDrive"}])
    for old, new in ((f"{old_conf}/gdrive-pins.txt", C.PINS), (f"{old_conf}/gdpin-pending", C.PENDING),
                     (f"{old_conf}/gdrive-recent.txt", C.RECENT)):
        for line in C.lines(old):
            C.add_line(new, "gdrive:" + line.strip("/"))
    if os.path.exists(f"{old_conf}/gdpin-settings.json") and not os.path.exists(C.SETTINGS_FILE):
        shutil.copy(f"{old_conf}/gdpin-settings.json", C.SETTINGS_FILE)
    if os.path.exists(f"{old_logs}/gdpin-history.jsonl") and not os.path.exists(C.HISTORY):
        with open(f"{old_logs}/gdpin-history.jsonl") as src, open(C.HISTORY, "w") as dst:
            for l in src:
                try:
                    r = json.loads(l); r.setdefault("drive", "gdrive"); dst.write(json.dumps(r) + "\n")
                except ValueError:
                    pass
    old_cache = f"{C.HOME}/Library/Caches/rclone-gdrive"
    if os.path.isdir(old_cache) and not os.path.exists(C.RCLONE_CACHE):
        os.rename(old_cache, C.RCLONE_CACHE)  # same volume: instant, keeps every downloaded file
    link_unified()
    print(f"migrated: {len(C.lines(C.PINS))} offline items, cache at {C.RCLONE_CACHE}")


def main(argv):
    cmd, args = (argv[0], argv[1:]) if argv else ("", [])
    if cmd == "pin":
        for d, rel in keys(args): pin(d, rel)
    elif cmd == "unpin":
        for d, rel in keys(args): unpin(d, rel)
    elif cmd == "status":
        if args:
            for d, rel in keys(args): status(d, rel)
        else:
            service_cmd()
    elif cmd in ("start", "stop", "restart"):
        import svccontrol
        if cmd == "restart" and svccontrol.wanted() == svccontrol.STOPPED:
            ok = svccontrol.start_service()
            cmd = "start"
        else:
            ok = {"start": svccontrol.start_service, "stop": svccontrol.stop_service,
                  "restart": svccontrol.restart_service}[cmd]()
        if not ok:
            print(f"drivepinner: could not {cmd} the service" + (" (isolated instance)" if svccontrol.ISOLATED else ""),
                  file=sys.stderr)
            sys.exit(1)
        print(f"DrivePinner service {'stopped' if cmd == 'stop' else 'started' if cmd == 'start' else 'restarted'}")
    elif cmd == "list":
        print("\n".join(C.lines(C.PINS)))
    elif cmd == "warm":
        warm()
    elif cmd == "keep-recent":
        days = args[0]
        for d, rel in keys(args[1:]): fetch(d, rel, ("-mtime", f"-{days}"))
    elif cmd == "daily":
        daily()
    elif cmd == "refresh":
        if args:
            for d, rel in keys(args): refresh(d, rel)
        else:
            for d in C.drives(): refresh(d)
    elif cmd in ("open", "link"):
        for d, rel in keys(args[:1]): open_or_link(cmd, d, rel)
    elif cmd == "drives":
        drives_cmd()
    elif cmd == "add-drive":  # add-drive <remote:> [name] [mount] [--online-only]
        flags = [a for a in args if a.startswith("--")]
        add_drive(*[a for a in args if not a.startswith("--")][:3], online_only="--online-only" in flags)
    elif cmd == "remove-drive":
        remove_drive(args[0])
    elif cmd == "clean":
        clean()
    elif cmd == "prune":
        prune("--dry" in args)
    elif cmd == "selfcheck":
        selfcheck(int(args[0]) if args else 0)
    elif cmd == "queue":
        queue()
    elif cmd == "sync-due":
        import syncjobs
        for r in syncjobs.run_due():
            print(f"{r['job']}: {r['status']} {r.get('error', '')}".rstrip())
    elif cmd == "reset-account":
        import auth
        auth.reset()
        print("web UI account removed: the next visit from another device shows 'Create your DrivePinner account'"
              if C.CONTAINER else "web UI account removed: create a new one in Settings")
    elif cmd == "migrate":
        migrate()
    elif cmd == "set-google-client":  # DrivePinner's built-in Google client without rebuilding the app
        import wizard
        if len(args) != 2:
            print("usage: drivepinner set-google-client <client_id> <client_secret>"); sys.exit(2)
        try:
            c = wizard.set_builtin_client("drive", *args)
        except ValueError:
            print("invalid client: the ID ends with .apps.googleusercontent.com, the secret is e.g. GOCSPX-..."); sys.exit(1)
        print(f"Google client {'set: ' + c[0] if c else 'removed'} ({wizard.USER_CLIENTS}); new Google drives use "
              f"{'it' if c else 'the next configured client or rclone default'}. Existing drives: Drives › Use DrivePinner's Google app.")
    elif cmd in ("gui", "web") and not C.MAC:
        print(f"http://127.0.0.1:{C.WEB_PORT}/" if cmd == "web" else f"rclone GUI: http://{C.GUI_ADDR}/ (inside the container only)")
    elif cmd == "gui":  # rclone web GUI, already logged in (password only in the URL opened locally)
        subprocess.run(["open", f"http://{C.GUI_ADDR}/login?user={C.RC_USER}&pass={C.rc_password()}"
                                f"&url=http%3A%2F%2F{C.RC_ADDR.replace(':', '%3A')}%2F"])
    elif cmd == "web":
        subprocess.run(["open", f"http://127.0.0.1:{C.WEB_PORT}/"])
    else:
        print(__doc__.split("\n\n", 2)[2]); sys.exit(2)


if __name__ == "__main__":
    # SIGTERM -> SystemExit so finally blocks run (fetch() would otherwise leave a stale line in active.txt
    # and the UI keeps showing "Preparing offline")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    main(sys.argv[1:])
