"""python3 tests/test_evict.py — unpin drops cached copies of a folder or a single file; unsaved edits stay."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
import cli, common as C

t = tempfile.mkdtemp()
C.cache_dir = lambda d: f"{t}/vfs"; C.meta_dir = lambda d: f"{t}/meta"
def put(rel, dirty=False):
    for base, body in ((f"{t}/vfs", "x" * 10), (f"{t}/meta", json.dumps({"Dirty": dirty}))):
        os.makedirs(os.path.dirname(f"{base}/{rel}"), exist_ok=True); open(f"{base}/{rel}", "w").write(body)
put("A/one.txt"); put("A/sub/two.txt"); put("A/edit.txt", dirty=True); put("f.py"); put("B/keep.txt")
assert cli.evict({}, "A") == 20
assert sorted(os.listdir(f"{t}/vfs/A")) == ["edit.txt", "sub"] and not os.listdir(f"{t}/vfs/A/sub")
assert cli.evict({}, "f.py") == 10 and not os.path.exists(f"{t}/vfs/f.py") and not os.path.exists(f"{t}/meta/f.py")
assert cli.evict({}, "missing") == 0 and os.path.exists(f"{t}/vfs/B/keep.txt")
print("ok")
