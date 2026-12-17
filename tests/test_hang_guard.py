"""python3 tests/test_hang_guard.py — a mount that stops answering is torn down after HUNG_AFTER probes; one that
answers (even with an error) is left alone."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
import service as S

S.PROBE_TIMEOUT = 0.5
S.C.log = lambda *a, **k: None
S.C.notify = lambda *a, **k: None
torn = []
S.kill_stale_servers = lambda path, force=False: torn.append(("kill", path, force))
S.force_unmount = lambda path: torn.append(("umount", path))
up = [True]
S.reachable = lambda d: up[0]

ok_dir = tempfile.mkdtemp()  # no .drivepinner file: cat fails at once, which still counts as an answer
M = lambda path, mode="online": type("M", (), {"path": path, "mode": mode, "d": {"id": "x", "name": "X"}})()
g = S.HangGuard({"a": M(ok_dir), "b": M("/hung"), "c": M("/off", "offline")})
real = S.subprocess.Popen
S.subprocess.Popen = lambda cmd, **k: real(["sleep", "30"] if cmd[1].startswith("/hung") else cmd, **k)

g.check()
assert torn == [] and g.fails == {ok_dir: 0, "/hung": 1}, (torn, g.fails)
first = g.procs["/hung"]
g.check()  # second miss: tear down; the still-hung probe child is reused, not piled up
assert g.procs["/hung"] is first
assert torn == [("kill", "/hung", True), ("umount", "/hung")], torn

# provider unreachable: the mount is kept, however long it does not answer
torn.clear(); up[0] = False
for _ in range(4):
    g.check()
assert torn == [] and g.fails["/hung"] == 4, (torn, g.fails)
up[0] = True; g.check()  # provider back but still no answer: torn down
assert torn == [("kill", "/hung", True), ("umount", "/hung")], torn
first.kill()
print("ok")
