"""bench.py MOUNT LABEL RCURL STALLFILE [RESTART_CMD] -> results/LABEL.json
Every touch of the mount runs in a child process with a timeout: a hung mount must not hang the bench."""
import json, os, subprocess, sys, threading, time, hashlib
M, LABEL, RC, STALL = sys.argv[1:5]
RESTART = sys.argv[5] if len(sys.argv) > 5 else ""
HERE = os.path.dirname(os.path.abspath(__file__)); DATA = os.path.join(HERE, "data")
R = {"label": LABEL, "files": [], "copies": [], "events": []}
def ev(*a): R["events"].append([round(time.time() - T0, 1), *a]); print(*a, flush=True)
T0 = time.time()

def child(code, timeout, *args):
    """(ok, seconds, output); hung -> ok=None. A child stuck in the kernel is left behind, never waited for."""
    t = time.time()
    p = subprocess.Popen([sys.executable, "-c", code, *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        out = p.communicate(timeout=timeout)[0]
        return p.returncode == 0, round(time.time() - t, 2), out.strip()[-300:]
    except subprocess.TimeoutExpired:
        p.kill()
        return None, round(time.time() - t, 2), "TIMEOUT"

STAT = "import os,sys; s=os.stat(sys.argv[1]); print(s.st_dev, s.st_ino)"
def ident(p):
    ok, _, out = child(STAT, 20, p)
    return out if ok else f"ERR {out}"

# ---- responsiveness monitor: stat a folder on the mount every second
mon = {"samples": 0, "slow2": 0, "hang10": 0, "max": 0.0, "unmounted": 0}
stop = False
def monitor():
    while not stop:
        ok, s, _ = child("import os,sys; os.listdir(sys.argv[1])", 10, os.path.join(M, "docs"))
        mon["samples"] += 1; mon["max"] = max(mon["max"], s)
        if ok is None: mon["hang10"] += 1
        elif s > 2: mon["slow2"] += 1
        if f" on {os.path.realpath(M)} " not in subprocess.run(["mount"], capture_output=True, text=True).stdout: mon["unmounted"] += 1
        time.sleep(1)
threading.Thread(target=monitor, daemon=True).start()

READ = """import sys, zipfile, zlib, struct
p, kind = sys.argv[1], sys.argv[2]
b = open(p, 'rb').read()
if kind in ('docx', 'xlsx'):
    import io; z = zipfile.ZipFile(io.BytesIO(b)); assert z.testzip() is None
elif kind == 'png':
    i = 8
    while i < len(b):
        n = struct.unpack('>I', b[i:i+4])[0]; t = b[i+4:i+8]; d = b[i+8:i+8+n]
        assert struct.unpack('>I', b[i+8+n:i+12+n])[0] == zlib.crc32(t + d); i += 12 + n
else:
    assert b.startswith(b'%PDF') and b.rstrip().endswith(b'%%EOF')
print(len(b))"""
EDIT = """import sys, os, zipfile, io, re, struct, zlib
p, kind, n = sys.argv[1], sys.argv[2], sys.argv[3]
d, f = os.path.split(p)
if kind in ('docx', 'xlsx'):                     # Office safe save: owner lock file, temp file, rename over
    lock = os.path.join(d, '~$' + f[2:]); open(lock, 'wb').write(b'bench')
    src = zipfile.ZipFile(io.BytesIO(open(p, 'rb').read()))
    tmp = os.path.join(d, f + '.tmp~'); out = zipfile.ZipFile(tmp, 'w', zipfile.ZIP_STORED)
    for i in src.infolist():
        data = src.read(i)
        if i.filename.endswith(('document.xml', 'sheet1.xml')): data = re.sub(rb'EDIT\\d+', b'EDIT' + n.encode(), data)
        out.writestr(i, data)
    out.close(); fd = os.open(tmp, os.O_RDONLY); os.fsync(fd); os.close(fd)
    os.replace(tmp, p); os.remove(lock)
elif kind == 'png':                               # Preview: rewrite the file in place
    b = open(p, 'rb').read(); body = b[:-12]
    t = b'tEXt' + b'bench\\0EDIT' + n.encode()
    with open(p, 'wb') as o:
        o.write(body + struct.pack('>I', len(t) - 4) + t + struct.pack('>I', zlib.crc32(t)) + b[-12:]); o.flush(); os.fsync(o.fileno())
else:                                             # PDF incremental update: append
    with open(p, 'ab') as o:
        o.write(b'%EDIT' + n.encode() + b'\\n%%EOF\\n'); o.flush(); os.fsync(o.fileno())
print('saved')"""
CHECK = """import sys; b = open(sys.argv[1], 'rb').read(); assert b'EDIT' + sys.argv[2].encode() in b, 'edit lost'; print('ok')"""

def kind(f): return f.rsplit(".", 1)[1]
ev("identity before", ident(M))
id_file = os.path.join(M, "docs/offline/rapor.docx")

# offline = fully downloaded beforehand (pinned); online = never read before
for f in sorted(os.listdir(os.path.join(DATA, "docs/offline"))):
    child("import sys; open(sys.argv[1],'rb').read()", 600, os.path.join(M, "docs/offline", f))
id_file0 = ident(id_file)
ONLY = os.environ.get("ONLY", "")
for state in (() if ONLY else ("online", "offline")):
    for f in sorted(os.listdir(os.path.join(DATA, "docs", state))):
        p = os.path.join(M, "docs", state, f); k = kind(f)
        o = child(READ, 180, p, k); e = child(EDIT, 180, p, k, "7") if o[0] else (False, 0, "skipped")
        c = child(CHECK, 60, p, "7") if e[0] else (False, 0, "skipped")
        r = {"state": state, "file": f, "open": o[:2], "save": e[:2], "check": c[0], "err": [x[2] for x in (o, e, c) if not x[0]]}
        R["files"].append(r); ev("file", r)

CP = "import shutil,sys; shutil.copytree(sys.argv[1], sys.argv[2], dirs_exist_ok=True); print('ok')"
def drain(limit=900):
    t, fails = time.time(), 0
    while time.time() - t < limit and fails < 5:
        try:
            out = subprocess.run(["curl", "-s", "-m", "5", "-X", "POST", RC + "vfs/stats"], capture_output=True, text=True).stdout
            dc = json.loads(out).get("diskCache", {})
            if dc.get("uploadsInProgress", 1) == 0 and dc.get("uploadsQueued", 1) == 0: return round(time.time() - t, 1)
        except Exception: fails += 1
        time.sleep(2)
    return None
for name in (() if ONLY else ("big", "small")):
    w = child(CP, 900, os.path.join(DATA, name), os.path.join(M, "copyin", name))
    up = drain() if w[0] else None
    rd = child(CP, 900, os.path.join(M, name), os.path.join(HERE, "out", LABEL, name))   # never cached: downloads
    same = subprocess.run(["diff", "-rq", os.path.join(DATA, name), os.path.join(HERE, "out", LABEL, name)], capture_output=True).returncode == 0 if rd[0] else False
    r = {"dir": name, "write": w[:2], "upload": up, "read": rd[:2], "identical": same, "err": [x[2] for x in (w, rd) if not x[0]]}
    R["copies"].append(r); ev("copy", r)

# ---- the 2026-12-16 incident: the provider stops answering while an uncached file is read
open(STALL, "w").close(); ev("stall on")
reader = subprocess.Popen([sys.executable, "-c", "import sys; open(sys.argv[1],'rb').read()", os.path.join(M, "docs/stall.bin")])
time.sleep(5); probes = []
for _ in range(12):
    a = child("import os,sys; os.listdir(sys.argv[1])", 15, os.path.join(M, "docs"))
    b = child("import sys; open(sys.argv[1],'rb').read()", 15, os.path.join(M, "docs/offline/belge.pdf"))
    probes.append((a[0], a[1], b[0], b[1])); time.sleep(3)
os.remove(STALL); ev("stall off")
t = time.time()
try: reader.wait(240); rd_end = round(time.time() - t, 1)
except subprocess.TimeoutExpired: rd_end = None
after = child(EDIT, 120, os.path.join(M, "docs/offline/resim.png"), "png", "8")
R["stall"] = {"ls_ok": sum(1 for p in probes if p[0]), "read_ok": sum(1 for p in probes if p[2]), "probes": len(probes),
              "max_ls": max(p[1] for p in probes), "max_read": max(p[3] for p in probes),
              "reader_ended_after_unstall": rd_end, "reader_rc": reader.returncode, "save_after": after[:2]}
ev("stall", R["stall"])

if RESTART:   # the server behind the mount is replaced; the mount itself must stay
    ev("restart"); t = time.time(); subprocess.run(RESTART, shell=True)
    back = None
    while time.time() - t < 180:
        if child("import os,sys; os.listdir(sys.argv[1])", 10, os.path.join(M, "docs"))[0]: back = round(time.time() - t, 1); break
        time.sleep(1)
    e = child(EDIT, 120, os.path.join(M, "docs/offline/tablo.xlsx"), "xlsx", "9")
    R["restart"] = {"back_after": back, "save_after": e[:2], "err": e[2] if not e[0] else ""}
    ev("restart", R["restart"])

time.sleep(3); stop = True
R["identity"] = {"mount_before": R["events"][0][2], "mount_after": ident(M), "file_before": id_file0, "file_after": ident(id_file)}
R["upload_final"] = drain(); R["monitor"] = mon; R["total_s"] = round(time.time() - T0)
os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
json.dump(R, open(os.path.join(HERE, "results", os.environ.get("OUT", LABEL) + ".json"), "w"), indent=1, ensure_ascii=False)
ev("done", R["identity"], mon)
