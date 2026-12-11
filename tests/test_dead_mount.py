"""DP-60: a mount rclone no longer serves but the mount table still lists is remounted; an rc error is not."""
import os, sys, tempfile, unittest

os.environ.setdefault("DRIVEPINNER_ROOT", tempfile.mkdtemp(prefix="dp-dead-"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))
import common as C  # noqa: E402
import service  # noqa: E402


class DeadMount(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.gettempdir(), "dp-dead-t")
        self.m = service.DriveMount({"id": "t", "remote": "gdrive:", "name": "T", "provider": "drive", "mount": self.path})
        self.m.set("online")
        self.calls = []
        self.m.unmount_online = lambda: self.calls.append("unmount")
        self.m.go_online = lambda: self.calls.append("online")
        self.saved = service.reachable, service.is_mounted, C.rc
        service.reachable = lambda d: True
        service.is_mounted = lambda p: True  # the dead entry is still in the mount table

    def tearDown(self):
        service.reachable, service.is_mounted, C.rc = self.saved

    def test_remounts_when_rclone_dropped_it(self):
        C.rc = lambda *a, **k: {"mountPoints": []}
        self.m.tick()
        self.assertEqual(self.calls, ["unmount", "online"])

    def test_healthy_mount_left_alone(self):
        C.rc = lambda *a, **k: {"mountPoints": [{"MountPoint": self.m.path}]}
        self.m.tick()
        self.assertEqual(self.calls, [])

    def test_rc_error_is_not_a_dead_mount(self):
        def boom(*a, **k):
            raise OSError("rc down")
        C.rc = boom
        self.m.tick()
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
