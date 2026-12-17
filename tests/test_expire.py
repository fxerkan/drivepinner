"""python3 tests/test_expire.py — DP-72: unused cached files expire after the setting, offline ones and unsaved edits never."""
import json, os, sys, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
import cli, common as C

t = tempfile.mkdtemp(); now = time.time()
C.cache_dir = lambda d: f"{t}/vfs"; C.meta_dir = lambda d: f"{t}/meta"
C.lines = lambda f: {C.PINS: ["g:Pinned"], C.EXCLUDES: ["g:Pinned/online"]}.get(f, [])
def put(rel, age_h, dirty=False):
    at = time.strftime("%Y-%m-%dT%H:%M:%S.123456789+00:00", time.gmtime(now - age_h * 3600))
    for base, body in ((f"{t}/vfs", "x" * 10), (f"{t}/meta", json.dumps({"ATime": at, "Dirty": dirty}))):
        os.makedirs(os.path.dirname(f"{base}/{rel}"), exist_ok=True); open(f"{base}/{rel}", "w").write(body)
put("old.txt", 200); put("new.txt", 10); put("edit.txt", 200, dirty=True)
put("Pinned/a.docx", 900); put("Pinned/online/b.pdf", 900)
assert cli.expire({"id": "g"}, 168, now) == 20
left = sorted(os.path.relpath(os.path.join(dp, f), f"{t}/vfs") for dp, _, fs in os.walk(f"{t}/vfs") for f in fs)
assert left == ["Pinned/a.docx", "edit.txt", "new.txt"], left
assert not os.path.exists(f"{t}/meta/old.txt") and os.path.exists(f"{t}/meta/Pinned/a.docx")
print("ok")
