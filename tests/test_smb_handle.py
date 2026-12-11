"""DP-63: on a FUSE-T SMB mount DrivePinner holds one file open (FUSE-T fails creates that get file handle 0)."""
import os, sys, tempfile, unittest

os.environ.setdefault("DRIVEPINNER_ROOT", tempfile.mkdtemp(prefix="dp-handle-"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))
import common as C  # noqa: E402
import service  # noqa: E402


class Handle(unittest.TestCase):
    def setUp(self):
        self.saved = (C.rc, service.is_mounted, service.set_aside, service.merge_stray, service.time.sleep,
                      C.settings, service.MOUNT_TYPES, service.kill_stale_servers)
        C.rc = lambda path, timeout=10, **p: {"id": "x"} if path == "serve/start" else {}
        service.is_mounted = lambda p: True
        service.set_aside = service.merge_stray = service.kill_stale_servers = lambda *a: None
        service.time.sleep = lambda s: None
        service.MOUNT_TYPES = ("cmount",)
        self.backend = "smb"
        s0 = self.saved[5]
        C.settings = lambda: dict(s0(), fuseBackend=self.backend)
        self.m = service.DriveMount({"id": "h", "remote": "gdrive:", "name": "H", "provider": "drive",
                                     "mount": tempfile.mkdtemp()})

    def tearDown(self):
        if self.m.handle is not None:
            os.close(self.m.handle)
        (C.rc, service.is_mounted, service.set_aside, service.merge_stray, service.time.sleep,
         C.settings, service.MOUNT_TYPES, service.kill_stale_servers) = self.saved

    def test_smb_mount_holds_a_file_until_unmount(self):
        self.assertTrue(self.m.mount_online())
        self.assertIsNotNone(self.m.handle)
        self.assertTrue(os.path.exists(os.path.join(self.m.path, service.HANDLE_FILE)))
        fd = self.m.handle
        self.m.unmount_online()
        self.assertIsNone(self.m.handle)
        with self.assertRaises(OSError):
            os.fstat(fd)  # closed before unmounting, or the unmount stays busy

    def test_nfs_mount_holds_nothing(self):
        self.backend = "nfs"
        self.assertTrue(self.m.mount_online())
        self.assertIsNone(self.m.handle)


if __name__ == "__main__":
    unittest.main()
