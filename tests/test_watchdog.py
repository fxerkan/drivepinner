"""python3 tests/test_watchdog.py — the watchdog reports mount reads stuck on a download, and never remounts."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
import service as S

READ = """goroutine 13817 [chan receive, locked to thread]:
github.com/rclone/rclone/vfs/vfscache/downloaders.(*Downloaders).Download(0x2b5ee43aa4d0, {0x1059f87a8?, 0x7?})
github.com/rclone/rclone/vfs/vfscache.(*Item).ReadAt(0x2b5ee6f05560, {0x144813400, 0x8000, 0x10000000000}, 0x0)
github.com/rclone/rclone/cmd/cmount.(*FS).Read(0x2b5edb65a000, {0x2b5edc551680, 0x8b}, {0x144813400}, 0x0, 0x3)"""
IDLE = """goroutine 30 [select]:
github.com/rclone/rclone/backend/drive.(*Fs).ChangeNotify.func1()"""
FAST = """goroutine 77 [running]:
github.com/rclone/rclone/vfs/vfscache.(*Item).ReadAt(0x1, {0x2}, 0x0)
github.com/rclone/rclone/cmd/cmount.(*FS).Read(0x3, {0x4}, {0x5}, 0x0, 0x3)"""

assert S.stuck_reads("\n\n".join([IDLE, READ, FAST])) == {("13817", "0x2b5ee6f05560")}
assert S.stuck_reads(IDLE) == set()

# the watchdog notifies once per episode and touches no mount
svc, notes, clock = S.Service(), [], [1000.0]
S.C.notify = lambda *a, **k: notes.append(a)
S.C.log = lambda *a, **k: None
S.C.rc_password = lambda: "x"
dumps = iter([READ, READ, READ, IDLE])
S.urllib.request.urlopen = lambda *a, **k: type("R", (), {"__enter__": lambda s: s, "__exit__": lambda *a: None,
                                                          "read": lambda s: next(dumps).encode()})()
S.time.time = lambda: clock[0]
for step in (0, 60, 130, 200):
    clock[0] = 1000.0 + step
    svc.watchdog()
assert len(notes) == 1 and svc.reported is False, notes
print("ok")
