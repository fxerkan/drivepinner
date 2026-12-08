"""python3 tests/test_warm_skip.py — warm/fetch reads only files missing from the VFS cache."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
import cli, common as C

root = tempfile.mkdtemp()
mount, meta, data = (os.path.join(root, x) for x in ("mnt", "meta", "data"))
for name, body, m in (("full.txt", b"abcd", {"Size": 4, "Rs": [{"Pos": 0, "Size": 4}]}),
                      ("part.txt", b"abcd", {"Size": 4, "Rs": [{"Pos": 0, "Size": 2}]}),
                      ("stale.txt", b"abcdef", {"Size": 4, "Rs": [{"Pos": 0, "Size": 4}]}),
                      ("new.txt", b"x", None)):
    for base in (mount, data):
        os.makedirs(base, exist_ok=True); open(os.path.join(base, name), "wb").write(body)
    if m:
        os.makedirs(meta, exist_ok=True); json.dump(m, open(os.path.join(meta, name), "w"))
C.mount_path, C.meta_dir, C.cache_dir = (lambda d: mount), (lambda d: meta), (lambda d: data)
got = sorted(os.path.basename(p) for p in cli.uncached({}, [os.path.join(mount, n) for n in
             ("full.txt", "part.txt", "stale.txt", "new.txt", "gone.txt")]))
assert got == ["new.txt", "part.txt", "stale.txt"], got
print("ok")
