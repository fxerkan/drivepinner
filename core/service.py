"""DrivePinner service (launchd com.fxerkan.drivepinner.service, run through DrivePinner.app; in the Docker
edition core/supervisor.py runs it).

- Runs one rclone `gui` process (RC API + rclone web GUI). The RC password is generated on every start, kept in the
  Keychain (Linux: a 0600 file in the config folder) and handed over in the environment, never on the command line (ps would show it).
- Mounts every enabled drive through RC (FUSE-T, rclone nfsmount as fallback; Linux: kernel FUSE, allow_other).
- Offline guarantee. rclone cannot create a cloud mount without network (it must look up the root folder). So when
  the provider is unreachable at start (or the cloud mount fails), the drive's folder gets a read-only mount of
  rclone's own cache, filtered to files that are completely downloaded (offline_index); the service probes the
  provider every few seconds and brings the cloud mount back when it is reachable. A cloud mount that is already up
  is never swapped when the network drops: apps keep their folder, cached files stay readable, writes wait to upload.
- Writes per-drive state to ~/.config/drivepinner/state.json for the web UI and the menu bar.
"""
import base64, filecmp, json, os, re, secrets, shutil, signal, socket, subprocess, sys, threading, time, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C
import offline_index
import serves

FUSE_T_LIB = "/usr/local/lib/libfuse-t.dylib"
SWITCH_AFTER = 2          # consecutive probes before switching offline -> online
MASK = re.compile(r"pass=[^&\s]+")
STUCK_AFTER = 120         # seconds a mount read may wait on a download before the watchdog reports it
WATCH_EVERY = 30
PROBE_EVERY = 20          # seconds between hang probes of each cloud mount
PROBE_TIMEOUT = 30        # a probe open() not answered in this many seconds is a failure
HUNG_AFTER = 2            # failed probes in a row before a hung mount is torn down (~1-2 min)

# Office's safe save works in "<file>.sb-<8 hex>-<6 chars>" next to the document and deletes it when done. On an SMB
# mount macOS renames a file deleted while open to .smbdelete*, so Office's rmdir fails and the folder stays. Every
# safe-save folder named in rclone's log is checked a minute later and removed if only Office temp files are left. DP-70
SAFE_SAVE_LOG = re.compile(r" : (.+?\.sb-[0-9a-f]{8}-\w{6})/")
SAFE_SAVE_DIR = re.compile(r"\.sb-[0-9a-f]{8}-\w{6}$")
SAFE_SAVE_TEMP = re.compile(r"(\.?~WR[A-Z]\d+(\.tmp)?|[0-9A-F]{8}\.MACTF|\.smbdelete\w+|\.DS_Store)$")
SAFE_SAVE_AGE = 60        # seconds Office gets to finish before its leftover folder is removed

# NFS mounts store extended attributes (macOS adds com.apple.provenance to every new file) as "._name" AppleDouble
# files, which then upload to the cloud; Office leaves "~$name" owner (lock) files behind after crashes and hangs.
# Both are named in rclone's log when written; "._" files go after a minute, "~$" files once they are 10 minutes old
# and their document is no longer open in Office. DP-73
JUNK_LOG = re.compile(r" : ((?:[^:\n]*/)?(?:\._|~\$)[^/:\n]+): ")
JUNK_AGE, OWNER_AGE = 60, 600

# libfuse-t plus local lock/flock ops (app/fuselock.c), bundled next to core/: without it Office opens every file
# on a FUSE-T SMB mount read-only. DP-68
LOCK_SHIM = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib", "libdpfuse.dylib")

ENV = dict(os.environ)
if os.path.exists(FUSE_T_LIB):  # macFUSE may be installed too: make cgofuse load FUSE-T
    ENV["CGOFUSE_LIBFUSE_PATH"] = LOCK_SHIM if os.path.exists(LOCK_SHIM) else FUSE_T_LIB


def vfs_opt(s):
    return {"CacheMode": "full", "CacheMaxSize": f"{s['cacheMaxSizeGB']}G", "CacheMaxAge": "87600h",  # DP-72: age eviction is cli.expire's, which skips offline files
            "WriteBack": f"{s['writeBackSeconds']}s", "DirCacheTime": "1000h", "PollInterval": f"{s['pollIntervalSeconds']}s",
            "ChunkStreams": int(s["chunkStreams"]), "ReadChunkSize": f"{s['readChunkSizeMB']}M", "ReadAhead": f"{s['readAheadMB']}M",
            # ponytail: one fixed mode, the mount ignores chmod. 0600 = what atomic writers (temp file + fchmod 0600,
            # e.g. claude-obsidian) set and then verify; with rclone's default 0644 they fail with RESULT_DRIFT
            # Linux: 0644 so other users and containers on the host can read the shared (:rshared) folders
            "FilePerms": 0o600 if C.MAC else 0o644}


def mount_opt(s, d, mtype="cmount"):
    if not C.MAC:  # Linux FUSE: AllowOther so the host and other containers can read the :rshared mount
        return {"VolumeName": d["name"], "AllowOther": True, "AttrTimeout": f"{s['attrTimeoutSec']}s"}
    o = {"VolumeName": d["name"], "NoAppleDouble": bool(s["fuseNoAppleDouble"]), "NoAppleXattr": bool(s["fuseNoAppleXattr"]),
         "AttrTimeout": f"{s['attrTimeoutSec']}s", "ExtraOptions": []}
    if mtype == "nfsmount":
        # mount_nfs defaults to NLM locks, which rclone's NFS server lacks: flock/lockf fail with ENOLCK and Office
        # opens every file read-only. Local locks work like the FUSE-T lock shim (DP-68). DP-71
        o["ExtraOptions"] = ["locallocks"]
        return o
    if s["fuseBackend"] == "smb":
        # nobonjour: mount //Guest@127.0.0.1:<port> directly. A Bonjour name (location=...) is advertised with
        # zeroconf and outlives a server that dies without a goodbye (pkill -9, service stop); the next mount
        # resolves that ghost, mount_smbfs fails after 30 s (exit 68) and the drive falls back to NFS. DP-69
        o["ExtraOptions"] += ["backend=smb", "nobonjour"]
    return o


# rclone mount types tried in order: FUSE-T (cmount) then NFS on the Mac, the kernel's FUSE on Linux
MOUNT_TYPES = ("cmount", "nfsmount") if C.MAC else ("mount",)


def reachable(d):
    host = C.host_of(d)
    if not host:
        return True  # self-hosted backends (S3, WebDAV, SFTP): let the mount itself fail
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    try:
        if proxy:  # behind a proxy (also how the offline tests cut the network): ask the proxy to connect
            u = urllib.parse.urlparse(proxy)
            s = socket.create_connection((u.hostname, u.port or 8080), timeout=3)
            s.sendall(f"CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n\r\n".encode())
            s.settimeout(5)
            ok = s.recv(64).split(b" ")[1:2] == [b"200"]
            s.close()
            return ok
        socket.create_connection((host, 443), timeout=3).close()
        return True
    except (OSError, IndexError):
        return False


def is_mounted(path):
    path = os.path.realpath(path)  # mount(8) prints /private/tmp for /tmp
    if not C.MAC:
        return any(mp == path for mp, *_ in C.linux_mounts())
    out = subprocess.run(["mount"], capture_output=True, text=True).stdout
    return any(f" on {path} (" in l or l.endswith(f" on {path}") for l in out.splitlines())


STRAY = f"{C.CONF}/stray"   # files apps wrote into a bare mount point, per drive: stray/<id>/<time>/...


def set_aside(d, path):
    """Move what apps wrote into the bare mount point while the drive was down to STRAY. rclone refuses a non-empty
    mount point, and mounting over it would hide the files; merge_stray() puts them into the drive once it is up."""
    if is_mounted(path):
        return
    try:
        names = os.listdir(path)
    except OSError:
        return
    if not names:
        return
    dest = os.path.join(STRAY, d["id"], time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(dest, exist_ok=True)
    for n in names:
        shutil.move(os.path.join(path, n), os.path.join(dest, n))
    C.log(f"{d['id']}: moved {len(names)} item(s) written into the unmounted folder to {dest}")


def merge_stray(d, path):
    """Copy set-aside files into the mounted drive. Never overwrites: an existing different file keeps its name and
    the set-aside copy gets ' (recovered <time>)'. The set-aside folder goes only when every copy verified."""
    base = os.path.join(STRAY, d["id"])
    for stamp in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        src_root, ok, n = os.path.join(base, stamp), True, 0
        for root, _, files in os.walk(src_root):
            for name in files:
                if name == ".DS_Store" or name.startswith("._"):
                    continue  # Finder/AppleDouble litter
                src = os.path.join(root, name)
                dst = os.path.join(path, os.path.relpath(src, src_root))
                try:
                    if os.path.exists(dst):
                        if filecmp.cmp(src, dst, shallow=False):
                            continue
                        stem, ext = os.path.splitext(dst)
                        dst = f"{stem} (recovered {stamp}){ext}"
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.copyfile(src, dst)  # no xattrs: the mount refuses some of them
                    ok = filecmp.cmp(src, dst, shallow=False) and ok
                    n += 1
                except OSError as e:
                    ok = False
                    C.log(f"{d['id']}: could not restore {src}: {e}")
        if ok:
            shutil.rmtree(src_root)
            C.log(f"{d['id']}: restored {n} file(s) written while the drive was down ({stamp})")
        else:
            C.notify(C.tr(f"{d['name']}: files kept aside", f"{d['name']}: dosyalar kenarda tutuluyor"),
                     C.tr(f"Some files written while the drive was down could not be copied in. They are safe in {src_root}",
                          f"Sürücü kapalıyken yazılan bazı dosyalar içeri kopyalanamadı. {src_root} içinde güvende."), "error")


def rclone_serves(path):
    """Is rclone still serving this mount? A dead FUSE-T/NFS session can leave its entry in the mount table, so
    is_mounted() alone keeps a dead drive "online" and apps fail to save (DP-60)."""
    try:
        mps = C.rc("mount/listmounts", timeout=5).get("mountPoints") or []
    except Exception:
        return True  # rc busy or restarting: don't tear down a mount on a hiccup
    path = os.path.realpath(path)
    return any(os.path.realpath(m.get("MountPoint", "")) == path for m in mps)


def migrate_backend():
    """0.9.7: FUSE-T's NFS backend hangs opening some files (QuickTime, Finder; DP-61), its SMB backend does not, and
    SMB is the default now. settings.json holds every default, so move a saved "nfs" once; choosing NFS again sticks."""
    try:
        raw = json.load(open(C.SETTINGS_FILE))
    except (OSError, ValueError):
        return
    if raw.get("fuseBackendSmb"):
        return
    raw["fuseBackend"], raw["fuseBackendSmb"] = "smb", True
    C.write_json(C.SETTINGS_FILE, raw)


UNMOUNT_CMDS = ((["umount", "-f"], ["diskutil", "unmount", "force"]) if C.MAC else
                (["fusermount3", "-uz"], ["fusermount", "-uz"], ["umount", "-l"]))  # lazy: never blocks on a busy mount


def force_unmount(path):
    for cmd in UNMOUNT_CMDS:
        if not is_mounted(path):
            return
        try:
            subprocess.run(cmd + [path], capture_output=True, timeout=20)
        except FileNotFoundError:
            continue
        except subprocess.TimeoutExpired:
            C.log(f"{path}: {cmd[0]} timed out")


def stuck_reads(dump):
    """Mount reads waiting on a download in a rclone goroutine dump: {(goroutine id, cache item)}."""
    out = set()
    for block in dump.split("\n\n"):
        if "cmount.(*FS).Read" in block and "Downloaders).Download" in block:
            item = re.search(r"vfscache\.\(\*Item\)\.ReadAt\((0x[0-9a-f]+)", block)
            out.add((block.split()[1], item.group(1) if item else ""))
    return out


HANDLE_FILE = ".drivepinner"   # held open on FUSE-T SMB mounts, see hold_handle


def sweep_safe_save(path, now=None):
    """Remove an Office safe-save folder that holds only Office temp files, none newer than SAFE_SAVE_AGE.
    True when the folder is gone (or never was a safe-save folder), False to try again later."""
    if not SAFE_SAVE_DIR.search(path) or not os.path.isdir(path):
        return True
    now = now or time.time()
    names = os.listdir(path)
    if any(not SAFE_SAVE_TEMP.match(n) for n in names):
        return True  # something that is not Office's: leave the folder alone
    if any(now - os.lstat(os.path.join(path, n)).st_mtime < SAFE_SAVE_AGE for n in names) or \
            now - os.lstat(path).st_mtime < SAFE_SAVE_AGE:
        return False
    for n in names:
        if not n.startswith(".smbdelete"):  # macOS deletes those when the last handle closes
            os.remove(os.path.join(path, n))
    try:
        os.rmdir(path)
    except OSError:
        return False  # an .smbdelete file is still open
    C.log(f"removed Office safe-save leftover {path}")
    return True


def sweep_junk(path, now=None, open_files=None):
    """Remove an AppleDouble "._" file or an unused Office "~$" owner file (see JUNK_LOG). True when it is gone,
    False to look again later."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return True
    age = (now or time.time()) - st.st_mtime
    if os.path.basename(path).startswith("._"):
        if age < JUNK_AGE:
            return False
    elif age < OWNER_AGE or C.owner_in_use(path, open_files):
        return False
    os.remove(path)
    C.log(f"removed leftover {path}")
    return True


def hold_handle(path):
    """FUSE-T 1.2.9 SMB backend bug: a file created while rclone hands out file handle 0 (no other file open on the
    mount) is answered with the attributes of the root folder, so the create fails with EISDIR / EIO ("echo > f",
    TextEdit and Word saves, cp). Holding one file open from right after the mount keeps handle 0 taken. DP-63."""
    p = os.path.join(path, HANDLE_FILE)
    try:
        if not os.path.exists(p):
            try:
                os.close(os.open(p, os.O_CREAT | os.O_RDONLY, 0o600))
            except OSError:
                pass  # this very create can hit the bug; the file is made anyway
        return os.open(p, os.O_RDONLY)
    except OSError as e:
        C.log(f"{path}: could not hold a file handle (new files may fail to save): {e}")
        return None


def kill_stale_servers(path, force=False):
    """FUSE-T 1.2.9 SMB: the go-nfsv4 server outlives its unmount (and ignores SIGTERM), keeping a port and a Bonjour
    name. Kill what is left for this mount point before mounting it again. force: also while still mounted (service
    start: the server's rclone is gone, and `umount -f` on its smbfs hangs in the kernel until the server dies)."""
    if C.MAC and (force or not is_mounted(path)):
        subprocess.run(["pkill", "-9", "-f", f"^/usr/local/bin/go-nfsv4 .* {re.escape(os.path.realpath(path))}$"],
                       capture_output=True)


class HangGuard:
    """A FUSE-T SMB server can stop answering while still alive: one read stuck on a download blocks every other
    request, and every process touching the mount (Finder, mds, this service's own loop, the menu bar) hangs in the
    kernel for hours (2026-12-16: 8 h). mount(8) and rclone's listmounts still say "mounted", so tick() never notices.
    This thread opens a file on the mount in a child process (a hung open() cannot be interrupted, so never in this
    process); after HUNG_AFTER unanswered probes it kills the mount's go-nfsv4 server and force-unmounts. Every
    blocked process then gets an error, and tick() remounts in seconds (the VFS is held, see hold_vfs).
    ponytail: a remount gives the folder a new identity (apps may forget saved folders); still better than a hang."""

    def __init__(self, mounts):
        self.mounts, self.procs, self.fails = mounts, {}, {}

    def probe(self, path):
        """True answered, False not (yet). At most one probe child per mount: a hung one is reused, not piled up."""
        p = self.procs.get(path)
        if p is None or p.poll() is not None:
            p = self.procs[path] = subprocess.Popen(["/bin/cat", os.path.join(path, HANDLE_FILE)],
                                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            p.wait(PROBE_TIMEOUT)
            return True  # an error (no such file, nfsmount) still means the server answered
        except subprocess.TimeoutExpired:
            return False

    def check(self):
        for m in list(self.mounts.values()):
            if m.mode != "online":
                self.fails.pop(m.path, None)
                continue
            if self.probe(m.path):
                self.fails[m.path] = 0
                continue
            n = self.fails[m.path] = self.fails.get(m.path, 0) + 1
            if n < HUNG_AFTER:
                continue
            if not reachable(m.d):
                # the provider is away: a stuck download ends with rclone's timeouts once it is back, a restart
                # cannot fix it, and every remount gives the folder a new identity (and may land on the fallback)
                if n == HUNG_AFTER:
                    C.log(f"{m.d['id']}: mount not answering and {C.host_of(m.d)} unreachable; keeping the mount")
                continue
            self.fails[m.path] = 0
            C.log(f"{m.d['id']}: mount not answering for {n * PROBE_TIMEOUT}+ s; restarting its server")
            C.notify(C.tr(f"{m.d['name']}: drive was frozen", f"{m.d['name']}: sürücü donmuştu"),
                     C.tr("It stopped answering, so DrivePinner restarted it. It is back in a few seconds.",
                          "Yanıt vermiyordu, DrivePinner yeniden başlattı. Birkaç saniye içinde geri gelir."), "warning")
            kill_stale_servers(m.path, force=True)
            force_unmount(m.path)

    def run(self):
        while True:
            time.sleep(PROBE_EVERY)
            try:
                self.check()
            except Exception as e:
                C.log(f"hang guard: {e}")


class DriveMount:
    def __init__(self, d):
        self.d = d
        self.path = C.mount_path(d)
        self.mode = "connecting"      # online | offline | error | connecting
        self.error = ""
        self.since = time.time()
        self.offline_proc = None
        self.bad = self.good = 0
        self.tries, self.retry_at = 0, 0.0   # transient provider errors (rate limits): retries with backoff
        self.hold = None                      # (rclone serve id, vfsOpt) keeping this drive's VFS alive, see hold_vfs
        self.handle = None                    # fd held open on a FUSE-T SMB mount, see hold_handle

    # ---- cloud mount through RC
    def mount_online(self):
        s = C.settings()
        opts = vfs_opt(s)
        if self.hold and self.hold[1] != opts:
            self.release_vfs()  # settings changed: the mount gets a new VFS, which must not share the cache with the old
        os.makedirs(self.path, exist_ok=True)
        kill_stale_servers(self.path)
        last = ""
        for mtype in MOUNT_TYPES:
            for _ in range(3):  # apps may write into the bare folder during the slow mount call: set aside, retry
                set_aside(self.d, self.path)
                try:
                    # a big cache is scanned before the mount answers (225k objects: ~2 min), so wait long
                    C.rc("mount/mount", timeout=900, fs=self.d["remote"], mountPoint=self.path, mountType=mtype,
                         vfsOpt=opts, mountOpt=mount_opt(s, self.d, mtype))
                    time.sleep(3)  # a FUSE mount can be accepted, then dropped seconds later
                    if is_mounted(self.path):
                        if mtype == "cmount" and s["fuseBackend"] == "smb":
                            self.handle = hold_handle(self.path)
                        self.set("online", "" if mtype != "nfsmount" else C.msg("fuseFallback"))
                        C.log(f"{self.d['id']}: online ({mtype})")
                        merge_stray(self.d, self.path)
                        self.hold_vfs(opts)
                        return True
                    last = f"{mtype}: mount disappeared"
                except Exception as e:
                    last = f"{mtype}: {e}"
                self.unmount_online()
                if mtype == "cmount":  # its server may still mount later, under the NFS fallback: stop it. DP-69
                    kill_stale_servers(self.path)
                    force_unmount(self.path)
                if "not empty" not in last:
                    break
        self.error = last
        C.log(f"{self.d['id']}: cloud mount failed: {last}")
        return False

    def unmount_online(self):
        if self.handle is not None:
            os.close(self.handle)  # an open file would keep the unmount busy
            self.handle = None
        try:
            C.rc("mount/unmount", timeout=15, mountPoint=self.path)
        except Exception:
            pass
        force_unmount(self.path)
        try:  # rclone may still hold the VFS after a forced unmount
            C.rc("mount/unmount", timeout=10, mountPoint=self.path)
        except Exception:
            pass

    def hold_vfs(self, opts):
        """Keep the drive's VFS alive across remounts: a local-only HTTP serve of the drive on a unix socket (mode 0600)
        with the mount's exact vfsOpt. rclone reuses a VFS with the same remote and options, so a remount takes seconds
        instead of rescanning the whole cache (225k objects: ~1 min of an unreachable drive). DP-61.
        ponytail: the VFS also stays up while the offline view reads the same cache; it may evict a file then."""
        if self.hold:
            return
        sock = os.path.join(C.CONF, f"hold-{self.d['id']}.sock")
        try:
            if os.path.exists(sock):
                os.unlink(sock)
            r = C.rc("serve/start", timeout=30, type="http", fs=self.d["remote"], addr="unix://" + sock, vfsOpt=opts)
            os.chmod(sock, 0o600)
            self.hold = (r["id"], opts)
        except Exception as e:
            C.log(f"{self.d['id']}: could not hold the VFS (remounts will rescan the cache): {e}")

    def release_vfs(self):
        h, self.hold = self.hold, None
        if h:
            try:
                C.rc("serve/stop", timeout=10, id=h[0])
            except Exception:
                pass

    # ---- offline mount of the local cache
    def mount_offline(self, reason):
        if not C.settings()["offlineFallback"]:
            return self.set("error", reason)
        cache = C.cache_dir(self.d)
        os.makedirs(cache, exist_ok=True)
        files_from = f"{C.CONF}/offline-{self.d['id']}.txt"
        n = 0
        with open(files_from, "w") as f:
            for rel in offline_index.index(C.meta_dir(self.d)):
                f.write(rel + "\n"); n += 1
        os.makedirs(self.path, exist_ok=True)
        set_aside(self.d, self.path)  # read-only view: written-in files wait in STRAY for the cloud mount
        log = open(C.LOG_RCLONE, "a")
        self.offline_proc = subprocess.Popen(
            [C.rclone_bin(), "mount", cache, self.path, "--read-only", "--files-from", files_from,
             "--volname", f"{self.d['name']} (offline)", "--dir-cache-time", "1000h", "--log-level", "NOTICE",
             *(["-o", "noappledouble", "-o", "noapplexattr"] if C.MAC else ["--allow-other"])],
            env=ENV, stdout=log, stderr=log)
        for _ in range(20):
            time.sleep(0.5)
            if is_mounted(self.path):
                break
        if not is_mounted(self.path):
            self.stop_offline()
            return self.set("error", C.msg("offlineViewFailed", reason=reason))
        self.set("offline", reason, files=n)
        C.log(f"{self.d['id']}: OFFLINE view with {n} cached files ({reason})")
        C.notify(C.tr(f"{self.d['name']}: offline", f"{self.d['name']}: çevrimdışı"),
                 C.tr(f"{n} downloaded files stay available (read-only) until the connection is back.",
                      f"İndirilmiş {n} dosya bağlantı gelene kadar açılabilir (salt okunur)."), "error")

    def stop_offline(self):
        p, self.offline_proc = self.offline_proc, None
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
        force_unmount(self.path)

    # ---- state machine
    def set(self, mode, error="", **extra):
        if mode != self.mode:
            self.since = time.time()
        self.mode, self.error, self.extra = mode, error, extra

    def go_online(self):
        was_offline = self.mode == "offline"
        self.stop_offline()
        if self.mount_online():
            self.tries, self.retry_at = 0, 0.0
            if C.lines(C.PENDING):  # downloads interrupted by a restart or the network: wake the queue agent
                with open(os.path.join(C.QUEUE, f"resume-{self.d['id']}.req"), "w") as f:
                    f.write("resume\n")
            if was_offline:
                C.notify(C.tr(f"{self.d['name']}: back online", f"{self.d['name']}: tekrar çevrimiçi"),
                         C.tr("Cloud mount restored; pending changes are uploading.",
                              "Bulut bağlantısı geri geldi; bekleyen değişiklikler yükleniyor."))
            return True
        if C.transient(self.error):
            # the provider is reachable but rate-limits us (e.g. Google's shared rclone client ID): not offline, not
            # an error. Stay "connecting" and try the cloud mount again after 15 s, 30 s, 60 s ... at most 5 min.
            self.tries += 1
            wait = C.backoff(self.tries)
            self.retry_at = time.time() + wait
            self.set("connecting", self.error, retryAt=int(self.retry_at), tries=self.tries)
            C.log(f"{self.d['id']}: provider is rate-limiting; retry {self.tries} in {wait}s")
            return False
        self.tries, self.retry_at = 0, 0.0
        self.mount_offline(self.error or C.msg("mountFailed"))
        return False

    def tick(self):
        up = reachable(self.d)
        self.good, self.bad = (self.good + 1, 0) if up else (0, self.bad + 1)
        if self.mode == "online":
            # Network lost mid-session (sleep, Wi-Fi change): keep the cloud mount. Its full VFS cache keeps serving
            # downloaded files and queues writes; swapping mounts would pull the folder out from under apps and
            # break the folder bookmarks they saved (e.g. Xnip's save location turns "unspecified").
            if self.bad == SWITCH_AFTER:
                C.log(f"{self.d['id']}: no connection to {C.host_of(self.d)}; keeping the cloud mount")
            if not is_mounted(self.path) or not rclone_serves(self.path):
                C.log(f"{self.d['id']}: cloud mount vanished, remounting")
                self.unmount_online()  # clears a dead entry left in the mount table
                self.go_online()
        elif self.mode in ("offline", "error", "connecting"):
            if self.offline_proc and self.offline_proc.poll() is not None:
                self.offline_proc = None
                self.mount_offline(self.error)  # offline view died: bring it back
            if self.retry_at:  # waiting out a provider rate limit
                if time.time() >= self.retry_at and up:
                    self.go_online()
                return
            if self.good >= SWITCH_AFTER or (self.mode == "connecting" and up):
                if not self.go_online():
                    self.good = 0  # wait for the next probes before trying the cloud again

    def snapshot(self):
        return {"mode": self.mode, "error": self.error, "since": int(self.since), "mount": self.path,
                **getattr(self, "extra", {})}


class Service:
    def __init__(self):
        self.mounts = {}
        self.rclone = None
        self.stopping = False
        self.serves_at = 0
        self.watch_at = 0
        self.waiting = {}     # stuck read -> first seen; the watchdog only reports, it never remounts
        self.reported = False
        self.safe_saves = {}  # leftover Office safe-save folder (path in the drive) -> first seen
        self.junk = {}        # '._' / '~$' file written through a mount (path in the drive) -> first seen, DP-73

    def start_rclone(self):
        pw = secrets.token_hex(24)
        C.set_rc_password(pw)
        env = dict(ENV, RCLONE_RC_USER=C.RC_USER, RCLONE_RC_PASS=pw)
        s = C.settings()
        args = [C.rclone_bin(), "gui", "--no-open-browser", "--addr", C.GUI_ADDR, "--api-addr", C.RC_ADDR,
                "--cache-dir", C.RCLONE_CACHE, "--log-level", "INFO",
                # fail fast on dead connections (defaults: 1 min connect, 5 min idle, 10 retries). A mount read waits
                # for up to 11 failed download attempts, and FUSE-T holds the whole folder meanwhile: keep each short
                "--contimeout", "10s", "--timeout", "30s", "--low-level-retries", "2",
                "--transfers", str(s["transfers"])]
        if s["transfersPaused"]:
            args += ["--bwlimit", C.PAUSE_RATE]
        elif s["bwLimit"]:
            args += ["--bwlimit", s["bwLimit"]]
        self.rclone = subprocess.Popen(args, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        threading.Thread(target=self.pump_log, daemon=True).start()
        for _ in range(30):
            try:
                C.rc("core/version", timeout=2)
                return
            except Exception:
                time.sleep(1)
        raise SystemExit("rclone RC did not start")

    def pump_log(self):
        # rclone gui prints its login URL with the password: mask it before it reaches the log
        with open(C.LOG_RCLONE, "a") as f:
            for line in self.rclone.stderr:
                f.write(MASK.sub("pass=***", line)); f.flush()
                m = SAFE_SAVE_LOG.search(line)
                if m:
                    self.safe_saves.setdefault(m.group(1), time.time())
                m = JUNK_LOG.search(line)
                if m:
                    self.junk.setdefault(m.group(1), time.time())

    def sweep_safe_saves(self):
        # ponytail: the log line has no drive name; try the path under every mount (sweep is a no-op where it's absent)
        for rel, seen in list(self.safe_saves.items()):
            try:
                done = all([sweep_safe_save(os.path.join(m.path, rel)) for m in list(self.mounts.values())])
            except OSError as e:
                done = False
                C.log(f"safe-save cleanup {rel}: {e}")
            if done or time.time() - seen > 3600:  # give up after an hour: a temp file stays open
                self.safe_saves.pop(rel, None)

    def sweep_junk_files(self):
        if not self.junk:
            return
        opened = C.office_open_files() if any(os.path.basename(r).startswith("~$") for r in self.junk) else set()
        for rel, seen in list(self.junk.items()):
            try:
                done = all([sweep_junk(os.path.join(m.path, rel), open_files=opened) for m in list(self.mounts.values())])
            except OSError as e:
                done = False
                C.log(f"leftover cleanup {rel}: {e}")
            if done or time.time() - seen > 86400:  # a document open for a day: the daily clean takes it later
                self.junk.pop(rel, None)

    def remount_requests(self):
        """Retry/Remount from the web UI: one drive id per line in REMOUNT (the web UI never talks to a mount)."""
        ids = C.lines(C.REMOUNT)
        if not ids:
            return
        C.write_lines(C.REMOUNT, [])
        for did in ids:
            m = self.mounts.get(did)
            if not m:
                continue
            C.log(f"{did}: remount requested")
            if not reachable(m.d):
                m.set(m.mode, C.tr("remount: no connection to ", "yeniden bağlama: bağlantı yok: ") + C.host_of(m.d))
                continue
            m.unmount_online()
            m.good = m.bad = 0
            m.retry_at = 0.0
            m.go_online()

    def restore_serves(self):
        """WebDAV shares: rclone forgets its servers on restart; bring them back (and follow drive/LAN changes)."""
        if time.time() - self.serves_at < 20 or not os.path.exists(serves.FILE):
            return
        self.serves_at = time.time()
        try:
            serves.ensure()
        except Exception as e:
            C.log(f"webdav shares: {e}")

    def write_state(self):
        C.write_json(C.STATE_FILE, {k: m.snapshot() for k, m in self.mounts.items()} |
                     {"_service": {"pid": os.getpid(), "at": int(time.time())}})

    def sync_drives(self):
        """Mount drives added in drives.json, unmount removed/disabled ones."""
        wanted = {d["id"]: d for d in C.drives()}
        for did in list(self.mounts):
            if did not in wanted or wanted[did]["mount"] != self.mounts[did].d["mount"]:
                m = self.mounts.pop(did)
                m.stop_offline(); m.unmount_online(); m.release_vfs()
        for did, d in wanted.items():
            if did not in self.mounts:
                m = self.mounts[did] = DriveMount(d)
                self.write_state()  # show "connecting" while a big cache is scanned
                if reachable(d):
                    m.go_online()
                else:
                    m.mount_offline(C.msg("noConnectionStart"))

    def run(self):
        signal.signal(signal.SIGTERM, lambda *_: self.stop())
        signal.signal(signal.SIGINT, lambda *_: self.stop())
        migrate_backend()
        for d in C.drives():  # stale mounts of a previous run (crash, kill -9)
            kill_stale_servers(C.mount_path(d), force=True)
            force_unmount(C.mount_path(d))
        self.start_rclone()
        threading.Thread(target=HangGuard(self.mounts).run, daemon=True).start()
        self.sync_drives()
        self.write_state()
        drives_mtime = os.path.getmtime(C.DRIVES_FILE) if os.path.exists(C.DRIVES_FILE) else 0
        while not self.stopping:
            time.sleep(C.settings()["probeSeconds"])
            if self.rclone.poll() is not None:
                C.log("rclone exited; restarting service")
                self.stop(code=1)
            mt = os.path.getmtime(C.DRIVES_FILE) if os.path.exists(C.DRIVES_FILE) else 0
            if mt != drives_mtime:
                drives_mtime = mt
                self.sync_drives()
            try:
                self.remount_requests()
            except Exception as e:
                C.log(f"remount error: {e}")
            for m in list(self.mounts.values()):
                try:
                    m.tick()
                except Exception as e:
                    C.log(f"{m.d['id']}: tick error: {e}")
            self.write_state()
            self.restore_serves()
            self.sweep_safe_saves()
            self.sweep_junk_files()
            self.watchdog()

    def watchdog(self):
        """Report mount reads stuck on a download (the provider stopped answering). Never remounts while the mount
        still answers; a mount that stops answering altogether is HangGuard's."""
        if time.time() - self.watch_at < WATCH_EVERY:
            return
        self.watch_at = now = time.time()
        try:
            req = urllib.request.Request(C.RC_URL + "debug/pprof/goroutine?debug=2", headers={"Authorization": "Basic " +
                                         base64.b64encode(f"{C.RC_USER}:{C.rc_password()}".encode()).decode()})
            with urllib.request.urlopen(req, timeout=10) as r:
                cur = stuck_reads(r.read().decode(errors="replace"))
        except Exception:
            return
        self.waiting = {k: self.waiting.get(k, now) for k in cur}
        old = [k for k, t in self.waiting.items() if now - t >= STUCK_AFTER]
        if old and not self.reported:
            self.reported = True
            mins = int((now - min(self.waiting[k] for k in old)) // 60)
            C.log(f"watchdog: {len(old)} mount read(s) waiting {mins}+ min on a download; the mount stays")
            C.notify(C.tr("Cloud is slow to answer", "Bulut yanıt vermekte gecikiyor"),
                     C.tr(f"{len(old)} file(s) have been opening for {mins}+ min. The drive stays mounted; it clears by itself.",
                          f"{len(old)} dosya {mins}+ dk'dır açılıyor. Sürücü bağlı kalıyor; kendiliğinden düzelir."), "warning")
        elif not old and self.reported:
            self.reported = False
            C.log("watchdog: mount reads flowing again")

    def stop(self, code=0):
        if self.stopping:
            return
        self.stopping = True
        for m in self.mounts.values():
            m.stop_offline(); m.unmount_online()
        if self.rclone and self.rclone.poll() is None:
            self.rclone.terminate()
            try:
                self.rclone.wait(15)
            except subprocess.TimeoutExpired:
                self.rclone.kill()
        C.write_json(C.STATE_FILE, {})
        os._exit(code)


if __name__ == "__main__":
    Service().run()
