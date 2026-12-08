"""python3 tests/test_stray.py — files written into an unmounted drive folder are set aside and merged back."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
import service as S

root = tempfile.mkdtemp()
mnt, drive = os.path.join(root, "mnt"), os.path.join(root, "drive")
S.STRAY = os.path.join(root, "stray")
S.C.notify = S.C.log = lambda *a, **k: None  # keep the real log clean
d = {"id": "gd", "name": "GD"}
w = lambda p, b: (os.makedirs(os.path.dirname(p), exist_ok=True), open(p, "w").write(b))
w(f"{mnt}/SB/new.md", "new"); w(f"{mnt}/SB/same.md", "same"); w(f"{mnt}/SB/diff.md", "mine"); w(f"{mnt}/.DS_Store", "x")
w(f"{drive}/SB/same.md", "same"); w(f"{drive}/SB/diff.md", "cloud")

S.set_aside(d, mnt)
assert os.listdir(mnt) == [], "mount point must be empty for rclone"
S.merge_stray(d, drive)  # stand-in for the mounted drive
r = lambda p: open(os.path.join(drive, p)).read()
assert r("SB/new.md") == "new" and r("SB/same.md") == "same" and r("SB/diff.md") == "cloud"
rec = [n for n in os.listdir(f"{drive}/SB") if n.startswith("diff (recovered ")]
assert len(rec) == 1 and r("SB/" + rec[0]) == "mine", rec
assert not os.path.exists(f"{drive}/.DS_Store")
assert os.listdir(os.path.join(S.STRAY, "gd")) == [], "verified batch is removed"
S.set_aside(d, mnt)  # empty folder: no-op
print("ok")

# Finder location name only when /etc/hosts resolves it (else FUSE-T shows "localhost")
h = os.path.join(root, "hosts"); open(h, "w").write("127.0.0.1 localhost fuse-t\n# 127.0.0.1 DrivePinner\n")
assert S.has_hosts_name("fuse-t", h) and not S.has_hosts_name("DrivePinner", h)
open(h, "a").write("127.0.0.1\tdrivepinner\n")
assert S.has_hosts_name("DrivePinner", h) and not S.has_hosts_name("x", os.path.join(root, "none"))
print("ok hosts")
