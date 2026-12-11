"""DP-61: SMB becomes the FUSE-T backend once; a mounted drive holds its VFS so remounts skip the cache rescan."""
import json, os, sys, tempfile, unittest

os.environ.setdefault("DRIVEPINNER_ROOT", tempfile.mkdtemp(prefix="dp-hold-"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))
import common as C  # noqa: E402
import service  # noqa: E402


class Migrate(unittest.TestCase):
    def setUp(self):
        self.saved = C.SETTINGS_FILE
        C.SETTINGS_FILE = os.path.join(tempfile.mkdtemp(), "settings.json")

    def tearDown(self):
        C.SETTINGS_FILE = self.saved

    def test_saved_nfs_moves_to_smb_once(self):
        C.write_json(C.SETTINGS_FILE, {"fuseBackend": "nfs", "transfers": 7})
        service.migrate_backend()
        self.assertEqual(C.settings()["fuseBackend"], "smb")
        self.assertEqual(C.settings()["transfers"], 7)
        C.save_settings({"fuseBackend": "nfs"})  # the user picks NFS again: it sticks
        service.migrate_backend()
        self.assertEqual(C.settings()["fuseBackend"], "nfs")

    def test_no_settings_file_defaults_to_smb(self):
        service.migrate_backend()
        self.assertFalse(os.path.exists(C.SETTINGS_FILE))
        self.assertEqual(C.settings()["fuseBackend"], "smb")


class Hold(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def rc(path, timeout=10, **p):
            self.calls.append((path, p))
            if path == "serve/start":
                open(p["addr"][len("unix://"):], "w").close()
                return {"id": f"http-{len(self.calls)}"}
            return {}
        self.saved = C.rc, service.is_mounted, service.set_aside, service.merge_stray, service.time.sleep
        C.rc, service.is_mounted = rc, lambda p: True
        service.set_aside = service.merge_stray = lambda *a: None
        service.time.sleep = lambda s: None
        self.m = service.DriveMount({"id": "h", "remote": "gdrive:", "name": "H", "provider": "drive",
                                     "mount": os.path.join(tempfile.mkdtemp(), "H")})

    def tearDown(self):
        C.rc, service.is_mounted, service.set_aside, service.merge_stray, service.time.sleep = self.saved

    def paths(self):
        return [c[0] for c in self.calls]

    def test_hold_started_once_and_kept_across_remounts(self):
        self.assertTrue(self.m.mount_online())
        self.assertTrue(self.m.mount_online())
        self.assertEqual(self.paths().count("serve/start"), 1)
        start = next(p for path, p in self.calls if path == "serve/start")
        mount = next(p for path, p in self.calls if path == "mount/mount")
        self.assertEqual(start["vfsOpt"], mount["vfsOpt"])  # same options, or rclone would not reuse the VFS
        self.assertTrue(start["addr"].startswith("unix://"))  # never a TCP port
        self.assertEqual(os.stat(start["addr"][7:]).st_mode & 0o777, 0o600)

    def test_changed_settings_release_the_old_vfs_before_mounting(self):
        self.m.mount_online()
        self.m.hold = (self.m.hold[0], {"CacheMode": "old"})
        self.calls.clear()
        self.m.mount_online()
        self.assertEqual(self.paths()[:2], ["serve/stop", "mount/mount"])
        self.assertIn("serve/start", self.paths())


if __name__ == "__main__":
    unittest.main()
