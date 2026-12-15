"""python3 tests/test_safe_save.py — Office safe-save leftovers are removed, nothing else is (DP-70)."""
import os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
import service as S
S.C.log = lambda *a: None  # keep the live app log clean

line = ("2026/12/15 16:33:12 ERROR : Kafein/P/Trendex - SoW v1.6.docx.sb-ae3425f4-n8zGHe/: "
        "Dir.Remove failed to remove directory: directory not empty")
assert S.SAFE_SAVE_LOG.search(line).group(1) == "Kafein/P/Trendex - SoW v1.6.docx.sb-ae3425f4-n8zGHe"
up = "2026/12/15 16:33:10 INFO  : Kafein/P/a.docx.sb-ae3425f4-zcbDgi/~WRL0658: vfs cache: queuing for upload in 1s"
assert S.SAFE_SAVE_LOG.search(up).group(1) == "Kafein/P/a.docx.sb-ae3425f4-zcbDgi"
assert not S.SAFE_SAVE_LOG.search("ERROR : Kafein/P/: Dir.Remove failed to remove directory: directory not empty")

root = tempfile.mkdtemp()
def make(name, files, age=120):
    d = os.path.join(root, name); os.mkdir(d)
    for f in files:
        open(os.path.join(d, f), "w").close()
    old = time.time() - age
    for p in [os.path.join(d, f) for f in files] + [d]:
        os.utime(p, (old, old))
    return d

later = time.time()
d = make("a.docx.sb-ae3425f4-zcbDgi", ["~WRL0658", ".~WRD0177", "19AF4160.MACTF"])
assert S.sweep_safe_save(d, later) and not os.path.exists(d)
d = make("b.docx.sb-ae3425f4-n8zGHe", [])
assert S.sweep_safe_save(d, later) and not os.path.exists(d)
d = make("c.docx.sb-ae3425f4-Abc123", ["~WRL0001"], age=5)      # Word may still be saving
assert not S.sweep_safe_save(d, later) and os.path.exists(d)
d = make("d.docx.sb-ae3425f4-Xyz789", ["~WRL0001", "notes.txt"])  # not only Office temp files
assert S.sweep_safe_save(d, later) and os.path.exists(d + "/notes.txt")
d = make("plain folder", ["~WRL0001"])                             # not a safe-save folder
assert S.sweep_safe_save(d, later) and os.path.exists(d + "/~WRL0001")
print("ok")
