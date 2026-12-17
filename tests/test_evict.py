"""python3 tests/test_evict.py — unpin drops cached copies of a folder or a single file; unsaved edits stay."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
import cli, common as C

t = tempfile.mkdtemp()
C.cache_dir = lambda d: f"{t}/vfs"; C.meta_dir = lambda d: f"{t}/meta"
C.rclone_open_files = lambda: set()
pins, ex = [], []
C.lines = lambda f: {C.PINS: pins, C.EXCLUDES: ex}.get(f, [])
G = {"id": "g"}
def put(rel, dirty=False):
    for base, body in ((f"{t}/vfs", "x" * 10), (f"{t}/meta", json.dumps({"Dirty": dirty}))):
        os.makedirs(os.path.dirname(f"{base}/{rel}"), exist_ok=True); open(f"{base}/{rel}", "w").write(body)
put("A/one.txt"); put("A/sub/two.txt"); put("A/edit.txt", dirty=True); put("f.py"); put("B/keep.txt")
assert cli.evict(G, "A") == 20
assert sorted(os.listdir(f"{t}/vfs/A")) == ["edit.txt", "sub"] and not os.listdir(f"{t}/vfs/A/sub")
assert cli.evict(G, "f.py") == 10 and not os.path.exists(f"{t}/vfs/f.py") and not os.path.exists(f"{t}/meta/f.py")
assert cli.evict(G, "missing") == 0 and os.path.exists(f"{t}/vfs/B/keep.txt")

# DP-77: freeing a folder keeps the offline files inside it, files open right now, and counts real disk bytes
pins[:] = ["g:K/pinned"]; ex[:] = ["g:K/pinned/online"]
put("K/a.txt"); put("K/open.txt"); put("K/pinned/b.txt"); put("K/pinned/online/c.txt"); put("K/part.bin")
with open(f"{t}/vfs/K/part.bin", "r+b") as f:
    f.truncate(64 << 20)  # sparse: 64 MB long, a few KB on disk
ino = os.stat(f"{t}/vfs/K/open.txt").st_ino
freed = cli.evict(G, "K", {ino})
left = sorted(os.path.relpath(os.path.join(dp, f), f"{t}/vfs/K") for dp, _, fs in os.walk(f"{t}/vfs/K") for f in fs)
assert left == ["open.txt", "pinned/b.txt"], left
assert 20 <= freed < 1 << 20, freed
print("ok")
