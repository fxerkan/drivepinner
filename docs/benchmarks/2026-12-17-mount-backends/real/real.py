"""real.py: main = rclone NFS server on a fixed port behind a kernel NFS mount, with a guard;
fallback = FUSE-T SMB on the same folder. Runs on the user's real Google Drive files, against an APFS clone of the real
VFS cache (nothing is downloaded again, the live ~/GoogleDrive is not touched). Writes go only to
gdrive:_DrivePinnerBench/real. Every touch of the mount runs in a child with a timeout.
Usage: python3 real.py WORKDIR SEL.json  -> WORKDIR/result.json"""
import json, os, signal, socket, subprocess, sys, threading, time, unicodedata

W, SEL = sys.argv[1], json.load(open(sys.argv[2]))
RCL = os.path.expanduser("~/bin/rclone-fuse")
M = os.path.expanduser("~/DPTest/GoogleDrive")           # the "drive folder" under test
AL = os.path.join(W, "aliases4")
SOCK, NFSPORT, PX = os.path.join(W, "rc4.sock"), 53410, 58090
COUNT, STALL = os.path.join(W, "down.count"), os.path.join(W, "stall")
REM = "gdrive:_DPBenchReal"
LIB = "/Applications/DrivePinner.app/Contents/Resources/lib/libdpfuse.dylib"
VOPT = {"CacheMode": "full", "CacheMaxSize": "60G", "CacheMaxAge": "168h", "WriteBack": "5s", "DirCacheTime": "1000h",
        "PollInterval": "60s", "ChunkStreams": 6, "ReadChunkSize": "128M", "ReadAhead": "0M", "FilePerms": 0o600}
R = {"events": [], "phases": {}}
T0 = time.time()
def ev(*a):
    R["events"].append([round(time.time() - T0, 1), *[str(x) for x in a]]); print(round(time.time() - T0, 1), *a, flush=True)

def child(code, timeout, *args):
    t = time.time()
    p = subprocess.Popen([sys.executable, "-c", code, *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        out = p.communicate(timeout=timeout)[0]
        return p.returncode == 0, round(time.time() - t, 2), out.strip()[-300:]
    except subprocess.TimeoutExpired:
        p.kill(); return None, round(time.time() - t, 2), "TIMEOUT"

def down():
    try: return int(open(COUNT).read())
    except Exception: return -1

def rc(cmd, timeout=30, **params):
    out = subprocess.run(["curl", "-s", "-m", str(timeout), "--unix-socket", SOCK, "-X", "POST", f"http://localhost/{cmd}",
                          "-H", "Content-Type: application/json", "-d", json.dumps(params)], capture_output=True, text=True)
    if out.returncode: raise RuntimeError(f"rc {cmd}: curl {out.returncode}")
    j = json.loads(out.stdout or "{}")
    if "error" in j: raise RuntimeError(f"rc {cmd}: {j['error']}")
    return j

def mounted():
    return [l for l in subprocess.run(["mount"], capture_output=True, text=True).stdout.splitlines() if f" on {M} " in l]

# ---------------------------------------------------------------- the stack: rclone process, VFS hold, NFS server
class Stack:
    rcd = nfs_id = handle = None
    mode = "nfs"
    block_port = False
    def start_rcd(self):
        if os.path.exists(SOCK): os.unlink(SOCK)
        env = dict(os.environ, HTTPS_PROXY=f"http://127.0.0.1:{PX}", CGOFUSE_LIBFUSE_PATH=LIB)
        self.rcd = subprocess.Popen([RCL, "rcd", "--rc-addr", "unix://" + SOCK, "--rc-no-auth", "--cache-dir", os.path.join(W, "cache3"),
                                     "--log-file", os.path.join(W, "rclone.log"), "--log-level", "INFO", "--contimeout", "10s",
                                     "--timeout", "30s", "--low-level-retries", "2", "--transfers", "4"], env=env,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        hs = os.path.join(W, "hold.sock")
        if os.path.exists(hs): os.unlink(hs)   # left behind by a killed process
        for _ in range(100):
            try: rc("core/version", 2); break
            except Exception: time.sleep(0.2)
        t = time.time()   # the VFS hold, like the service: the cache is scanned once per process
        rc("serve/start", 900, type="http", fs="gdrive:", addr="unix://" + os.path.join(W, "hold.sock"), vfsOpt=VOPT)
        return round(time.time() - t, 1)
    def start_nfs(self):
        blk = None
        if self.block_port:   # test: the NFS server cannot come up
            blk = socket.socket(); blk.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try: blk.bind(("127.0.0.1", NFSPORT)); blk.listen(1)
            except OSError: pass
        try:
            self.nfs_id = rc("serve/start", 60, type="nfs", fs="gdrive:", addr=f"127.0.0.1:{NFSPORT}", vfsOpt=VOPT,
                             nfs_cache_type="disk", nfs_cache_dir=os.path.join(W, "nfsh4"))["id"]
        finally:
            if blk: self.blocker = blk
    def mount_nfs(self):
        os.makedirs(M, exist_ok=True)
        subprocess.run(["/sbin/mount", "-t", "nfs", "-o", f"port={NFSPORT},mountport={NFSPORT},vers=3,tcp,locallocks,hard,intr,actimeo=1",
                        "127.0.0.1:/", M], check=True, timeout=60)
    def kill_rcd(self):
        if self.rcd:
            self.rcd.kill(); self.rcd.wait()
        subprocess.run(["pkill", "-9", "-f", f"rcd --rc-addr unix://{SOCK}"])
        self.nfs_id = None
    def mount_smb(self):
        rc("mount/mount", 900, fs="gdrive:", mountPoint=M, mountType="cmount", vfsOpt=VOPT,
           mountOpt={"VolumeName": "GoogleDrive", "NoAppleDouble": True, "NoAppleXattr": True, "AttrTimeout": "30s",
                     "ExtraOptions": ["backend=smb", "nobonjour"]})
        for _ in range(30):
            if mounted(): break
            time.sleep(1)
        p = os.path.join(M, ".drivepinner")   # as service.hold_handle (DP-63)
        if not os.path.exists(p):
            try: os.close(os.open(p, os.O_CREAT | os.O_RDONLY, 0o600))
            except OSError: pass
        try: self.handle = os.open(p, os.O_RDONLY)
        except OSError as e: ev("hold handle failed", e)
        self.mode = "smb"
    def unmount(self):
        if self.handle is not None:
            try: os.close(self.handle)
            except OSError: pass
            self.handle = None
        if self.mode == "smb":
            try: rc("mount/unmount", 15, mountPoint=M)
            except Exception: pass
        for cmd in (["umount", "-f", M], ["diskutil", "unmount", "force", M]):
            if not mounted(): break
            try: subprocess.run(cmd, timeout=30, capture_output=True)
            except subprocess.TimeoutExpired: pass
        return not mounted()
S = Stack()
PROBE_FILE = SEL['cached']['docx'][1]   # a real, cached file

# ---------------------------------------------------------------- the guard (test timings: 5 s probe, 10 s timeout, 2 misses)
PROBE_EVERY, PROBE_TIMEOUT, MISSES = 5, 10, 2
class Guard:
    def __init__(self): self.on, self.misses, self.log, self.busy = True, 0, [], False
    def probe(self): return child("import os,sys; open(sys.argv[1],'rb').read(1); os.listdir(sys.argv[2])", PROBE_TIMEOUT,
                                  os.path.join(M, PROBE_FILE), M)[0]
    def run(self):
        while True:
            time.sleep(PROBE_EVERY)
            if not self.on: continue
            if self.probe(): self.misses = 0; continue
            self.misses += 1
            if self.misses >= MISSES:
                self.busy = True
                try: self.recover()
                except Exception as e: self.note("recover error", repr(e)[:200])
                self.busy = False; self.misses = 0
    def note(self, *a): self.log.append([round(time.time() - T0, 1), *a]); ev("guard", *a)
    def recover(self):
        t = time.time(); self.note("no answer", f"{PROBE_EVERY * MISSES}+ s")
        if S.mode == "nfs":
            try: rc("core/version", 5); alive = True
            except Exception: alive = False
            if alive:   # the process answers: the provider is slow/away. Restarting rclone cannot fix that
                try:      # (a new process cannot even start without the provider). Restart only the front end
                    if S.nfs_id: rc("serve/stop", 5, id=S.nfs_id)
                    S.start_nfs()
                    if self.probe(): return self.note("front end restarted", round(time.time() - t, 1))
                except Exception as e: self.note("front end restart failed", str(e)[:120])
                if S.nfs_id: return self.note("process alive, provider not answering: mount kept, waiting")
            S.kill_rcd()   # 2) the whole rclone process: same port, the kernel mount stays
            scan = S.start_rcd(); self.note("rclone restarted, cache scan s", scan)
            for i in range(3):
                try: S.start_nfs(); break
                except Exception as e: self.note("nfs start failed", i + 1, str(e)[:120]); time.sleep(2)
            else:   # 3) NFS cannot come up: FUSE-T SMB on the same folder
                ok = S.unmount(); self.note("nfs mount removed", ok)
                S.mount_smb(); return self.note("fallback FUSE-T SMB", round(time.time() - t, 1))
            if self.probe(): return self.note("process restarted", round(time.time() - t, 1))
            self.note("still no answer after restart", round(time.time() - t, 1))
        else:
            S.unmount(); S.mount_smb(); self.note("smb remounted", round(time.time() - t, 1))
G = Guard()

# ---------------------------------------------------------------- file checks
READ = """import sys, zipfile, zlib, struct, io
p, kind = sys.argv[1], sys.argv[2]
b = open(p, 'rb').read()
if kind in ('docx', 'xlsx'): assert zipfile.ZipFile(io.BytesIO(b)).testzip() is None
elif kind == 'png':
    i = 8
    while i < len(b):
        n = struct.unpack('>I', b[i:i+4])[0]; t = b[i+4:i+8]; d = b[i+8:i+8+n]
        assert struct.unpack('>I', b[i+8+n:i+12+n])[0] == zlib.crc32(t + d); i += 12 + n
else: assert b.startswith(b'%PDF') and b'%%EOF' in b[-4096:]
print(len(b))"""
EDIT = """import sys, os, zipfile, io, struct, zlib
p, kind, n = sys.argv[1], sys.argv[2], sys.argv[3]; mark = ('DPEDIT' + n).encode()
d, f = os.path.split(p)
if kind in ('docx', 'xlsx'):                     # Office safe save: owner lock file, temp file, rename over
    lock = os.path.join(d, '~$' + f[2:]); open(lock, 'wb').write(b'bench')
    src = zipfile.ZipFile(io.BytesIO(open(p, 'rb').read()))
    tmp = os.path.join(d, f + '.tmp~'); out = zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED)
    for i in src.infolist():
        if i.filename != 'dpbench.txt': out.writestr(i, src.read(i))
    out.writestr(zipfile.ZipInfo('dpbench.txt'), mark, zipfile.ZIP_STORED)
    out.close(); fd = os.open(tmp, os.O_RDONLY); os.fsync(fd); os.close(fd)
    os.replace(tmp, p); os.remove(lock)
elif kind == 'png':                               # Preview: rewrite in place
    b = open(p, 'rb').read(); t = b'tEXt' + b'bench\\0' + mark
    with open(p, 'wb') as o:
        o.write(b[:-12] + struct.pack('>I', len(t) - 4) + t + struct.pack('>I', zlib.crc32(t)) + b[-12:]); o.flush(); os.fsync(o.fileno())
else:                                             # PDF incremental update: append
    with open(p, 'ab') as o: o.write(b'%' + mark + b'\\n%%EOF\\n'); o.flush(); os.fsync(o.fileno())
print('saved')"""
CHECK = "import sys; assert ('DPEDIT' + sys.argv[2]).encode() in open(sys.argv[1], 'rb').read(), 'edit lost'; print('ok')"
STAT = "import os,sys; s=os.stat(sys.argv[1]); print(s.st_dev, s.st_ino)"
def kind(p): return p.rsplit(".", 1)[1].lower()
def ident(p): ok, _, out = child(STAT, 20, p); return out if ok else f"ERR {out}"

def read_set(paths, label):
    rows = []
    for rel in paths:
        d0 = down(); o = child(READ, 240, os.path.join(M, rel), kind(rel))
        rows.append({"file": rel, "ok": o[0], "s": o[1], "MB": round(int(o[2]) / 1e6, 2) if o[0] else None,
                     "downMB": round((down() - d0) / 1e6, 2), "err": "" if o[0] else o[2]})
        ev(label, rows[-1])
    return rows

RUN = str(int(time.time()))[-5:]
def edit_set(phase, n):
    n = n + "r" + RUN
    rows = []
    for k in ("docx", "xlsx", "pdf", "png"):
        for state in ("online", "offline"):
            p = os.path.join(M, "_DPBenchReal", phase, f"{k}_{state}.{k}")
            pre = child(READ, 240, p, k) if state == "offline" else (True, 0, "")   # offline = read (cached) first
            e = child(EDIT, 240, p, k, n) if pre[0] else (False, 0, "skipped")
            c = child(CHECK, 60, p, n) if e[0] else (False, 0, "skipped")
            rows.append({"file": f"{k}_{state}", "save_ok": e[0], "save_s": e[1], "check": c[0], "err": [x[2] for x in (pre, e, c) if not x[0]]})
            ev("edit", phase, rows[-1])
    return rows

# ---------------------------------------------------------------- Finder aliases and sidebar-style bookmarks
TARGETS = {"root": "", "folder": "FX/CV", "cached_pdf": SEL["cached"]["pdf"][0], "file_docx": SEL["cached"]["docx"][1]}
MAKE_BM = """ObjC.import('Foundation'); function run(a){var u=$.NSURL.fileURLWithPath(a[0]);
var d=u.bookmarkDataWithOptionsIncludingResourceValuesForKeysRelativeToURLError(0,$(),$(),null); return d.writeToFileAtomically(a[1],true)}"""
RESOLVE = """ObjC.import('Foundation'); function run(a){var o=(1<<8)|(1<<9); var u;
if(a[1]=='alias'){u=$.NSURL.URLByResolvingAliasFileAtURLOptionsError($.NSURL.fileURLWithPath(a[0]),o,null)}
else{var st=Ref(); u=$.NSURL.URLByResolvingBookmarkDataOptionsRelativeToURLBookmarkDataIsStaleError($.NSData.dataWithContentsOfFile(a[0]),o,$(),st,null)}
return (u && u.path) ? u.path.js : 'UNRESOLVED'}"""
def osa(js, timeout, *args):
    try:
        p = subprocess.run(["osascript", "-l", "JavaScript", "-e", js, *args], capture_output=True, text=True, timeout=timeout)
        return (p.stdout or p.stderr).strip()
    except subprocess.TimeoutExpired: return "TIMEOUT"
def make_aliases():
    os.makedirs(AL, exist_ok=True)
    for k, rel in TARGETS.items():
        tgt = os.path.join(M, rel) if rel else M
        r = subprocess.run(["osascript", "-e", f'tell application "Finder" to set a to make new alias file at (POSIX file "{AL}" as alias) '
                            f'to (POSIX file "{tgt}" as alias)', "-e", f'tell application "Finder" to set name of a to "alias_{k}"'],
                           capture_output=True, text=True, timeout=60)
        if r.returncode: ev("alias create failed", k, r.stderr.strip()[:200])
        osa(MAKE_BM, 30, tgt, os.path.join(AL, f"bm_{k}.bookmark"))
def check_aliases(label):
    out = {}
    for k, rel in TARGETS.items():
        want = os.path.join(M, rel) if rel else M
        for typ, f in (("alias", f"alias_{k}"), ("bookmark", f"bm_{k}.bookmark")):
            got = osa(RESOLVE, 25, os.path.join(AL, f), typ)
            opens = child("import os,sys; os.listdir(sys.argv[1]) if os.path.isdir(sys.argv[1]) else open(sys.argv[1],'rb').read(1)", 20, got)[0] if got.startswith("/") else False
            same = unicodedata.normalize("NFC", got.rstrip("/")) == unicodedata.normalize("NFC", want.rstrip("/"))
            out[f"{typ}:{k}"] = "OK" if same and opens else f"{'same path, does not open' if same else got}"
    ev("aliases", label, out); return out

# ---------------------------------------------------------------- phases
def snapshot(label):
    return {"label": label, "mount": (mounted() or ["-"])[0].split(" (")[0][:60], "type": S.mode, "dev": ident(M),
            "file": ident(os.path.join(M, TARGETS["cached_pdf"]))}

def phase(name, fn):
    ev("==== phase", name); t = time.time(); P = {"t0": round(t - T0, 1)}
    try: fn(P)
    except Exception as e: P["error"] = repr(e); ev("phase error", name, e)
    P["s"] = round(time.time() - t, 1); P["after"] = snapshot(name); P["aliases"] = check_aliases(name)
    R["phases"][name] = P; ev("phase result", name, {k: v for k, v in P.items() if k not in ("cached", "uncached", "edits")})

def wait_answer(limit):
    t = time.time()
    while time.time() - t < limit:
        if child("import os,sys; open(sys.argv[1],'rb').read(1); os.listdir(sys.argv[2])", 10, os.path.join(M, PROBE_FILE), M)[0]:
            return round(time.time() - t, 1)
        time.sleep(1)
    return None

def p1(P):
    t = time.time(); P["cache_scan_s"] = S.start_rcd(); S.start_nfs(); S.mount_nfs(); P["mount_up_s"] = round(time.time() - t, 1)
    seen = child("import os,sys; print(len(os.listdir(sys.argv[1])))", 60, os.path.join(M, "_DPBenchReal/A"))
    assert seen[0] and seen[2] == "8", f"bench copies not visible: {seen}"
    P["before"] = snapshot("start"); make_aliases()
    P["cached"] = read_set([p for k in SEL["cached"] for p in SEL["cached"][k]], "cached")
    P["uncached"] = read_set([SEL["uncached"][k][0] for k in SEL["uncached"]], "uncached")
    P["edits"] = edit_set("A", "1")

def p2(P):   # NFS front end restart (in-process): kernel mount must not notice beyond a pause
    blocked = subprocess.Popen([sys.executable, "-c", READ, os.path.join(M, SEL["cached"]["xlsx"][0]), "xlsx"])
    t = time.time(); rc("serve/stop", 10, id=S.nfs_id); S.start_nfs(); P["restart_s"] = round(time.time() - t, 1)
    P["answer_after_s"] = wait_answer(60)
    try: P["client_during_restart_rc"] = blocked.wait(60)
    except subprocess.TimeoutExpired: P["client_during_restart_rc"] = "hung"
    P["cached"] = read_set(SEL["cached"]["pdf"], "cached")

def p3(P):   # the 2026-12-16 incident: server alive but silent. SIGSTOP the rclone process, the guard must recover
    os.kill(S.rcd.pid, signal.SIGSTOP); t = time.time(); ev("rclone stopped (silent)")
    reader = subprocess.Popen([sys.executable, "-c", READ, os.path.join(M, SEL["cached"]["docx"][0]), "docx"])
    saver = subprocess.Popen([sys.executable, "-c", EDIT, os.path.join(M, "_DPBenchReal/B/docx_online.docx"), "docx", "2r" + RUN])
    time.sleep(3)
    while G.misses or G.busy or time.time() - t < PROBE_EVERY * MISSES + PROBE_TIMEOUT:
        if time.time() - t > 600: break
        time.sleep(1)
    P["recovered_after_s"] = round(time.time() - t, 1)
    for name, p in (("reader", reader), ("saver", saver)):
        try: P[f"{name}_during_hang_rc"] = p.wait(120)
        except subprocess.TimeoutExpired: P[f"{name}_during_hang_rc"] = "hung"
    P["save_during_hang_check"] = child(CHECK, 60, os.path.join(M, "_DPBenchReal/B/docx_online.docx"), "2r" + RUN)[0]
    P["cached"] = read_set([p for k in SEL["cached"] for p in SEL["cached"][k]], "cached")
    P["uncached"] = read_set([SEL["uncached"][k][1] for k in SEL["uncached"]], "uncached")
    P["edits"] = edit_set("B", "3")

def p4(P):   # the provider stops answering while an uncached file is read
    open(STALL, "w").close(); ev("stall on")
    reader = subprocess.Popen([sys.executable, "-c", READ, os.path.join(M, SEL["stall"]), "pdf"])
    time.sleep(4); probes = []
    for _ in range(10):
        a = child("import os,sys; os.listdir(sys.argv[1])", 10, os.path.join(M, "FX/CV"))
        b = child(READ, 10, os.path.join(M, SEL["cached"]["png"][0]), "png")
        probes.append((a[0], a[1], b[0], b[1])); time.sleep(3)
    os.remove(STALL); ev("stall off")
    t = time.time()
    try: reader.wait(240); P["reader_done_after_unstall_s"] = round(time.time() - t, 1)
    except subprocess.TimeoutExpired: P["reader_done_after_unstall_s"] = None
    P["reader_rc"] = reader.returncode
    P["ls_ok"] = f"{sum(1 for p in probes if p[0])}/{len(probes)}"; P["cached_read_ok"] = f"{sum(1 for p in probes if p[2])}/{len(probes)}"
    P["max_ls_s"] = max(p[1] for p in probes); P["max_cached_s"] = max(p[3] for p in probes)
    while G.busy: time.sleep(1)
    P["answer_after_s"] = wait_answer(120)

def p5(P):   # NFS cannot come back at all: the guard falls back to FUSE-T SMB in the same folder
    S.block_port = True
    os.kill(S.rcd.pid, signal.SIGSTOP); t = time.time(); ev("rclone stopped, NFS port will be taken")
    time.sleep(3)
    while G.misses or G.busy or time.time() - t < PROBE_EVERY * MISSES + PROBE_TIMEOUT:
        if time.time() - t > 900: break
        time.sleep(1)
    P["switched_after_s"] = round(time.time() - t, 1)
    P["cached"] = read_set([p for k in SEL["cached"] for p in SEL["cached"][k]], "cached")
    P["uncached"] = read_set([SEL["uncached"][k][2] for k in SEL["uncached"]], "uncached")
    P["edits"] = edit_set("C", "4")

def p6(P):   # back to the main method once NFS can run again
    G.on = False; S.block_port = False
    try: S.blocker.close()
    except Exception: pass
    t = time.time(); S.unmount(); S.mode = "nfs"; S.start_nfs(); S.mount_nfs(); P["back_s"] = round(time.time() - t, 1)
    P["cached"] = read_set(SEL["cached"]["pdf"], "cached")

if __name__ == "__main__":
    SEL["stall"] = SEL.get("stall")
    subprocess.Popen([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "proxy_count.py"), str(PX), STALL, COUNT],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    try:
        phase("1 main start", p1)
        threading.Thread(target=G.run, daemon=True).start()
        phase("2 nfs front end restart", p2)
        phase("3 silent server (guard)", p3)
        phase("4 provider stall", p4)
        phase("5 fallback to FUSE-T SMB", p5)
        phase("6 back to NFS", p6)
    finally:
        R["guard"] = G.log; R["down_total_MB"] = round(down() / 1e6, 1); R["total_s"] = round(time.time() - T0)
        json.dump(R, open(os.path.join(W, "result.json"), "w"), indent=1, ensure_ascii=False, default=str)
        ev("done")
