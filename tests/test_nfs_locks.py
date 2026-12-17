"""DP-71: the NFS fallback mounts with local locks (else Office opens files read-only); FUSE-T options unchanged."""
import os, sys, tempfile, unittest

os.environ.setdefault("DRIVEPINNER_ROOT", tempfile.mkdtemp(prefix="dp-nfslocks-"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))
import common as C  # noqa: E402
import service  # noqa: E402


class NfsLocks(unittest.TestCase):
    def test_options(self):
        if not C.MAC:
            self.skipTest("macOS mount options")
        s, d = dict(C.settings(), fuseBackend="smb"), {"name": "G"}
        self.assertEqual(service.mount_opt(s, d, "nfsmount")["ExtraOptions"], ["locallocks"])
        self.assertEqual(service.mount_opt(s, d, "cmount")["ExtraOptions"], ["backend=smb", "nobonjour"])

    def test_mount_online_passes_type(self):
        seen, saved = [], (C.rc, service.is_mounted, service.set_aside, service.merge_stray, service.time.sleep,
                           service.kill_stale_servers, service.force_unmount, service.MOUNT_TYPES)
        def rc(path, timeout=10, **p):
            if path == "mount/mount":
                seen.append((p["mountType"], p["mountOpt"].get("ExtraOptions")))
                if p["mountType"] == "cmount":
                    raise RuntimeError("cmount failed")
            return {"id": "x"}
        C.rc, service.is_mounted = rc, lambda p: True
        service.set_aside = service.merge_stray = service.kill_stale_servers = service.force_unmount = lambda *a: None
        service.time.sleep = lambda s: None
        service.MOUNT_TYPES = ("cmount", "nfsmount")
        try:
            m = service.DriveMount({"id": "n", "remote": "gdrive:", "name": "N", "provider": "drive", "mount": tempfile.mkdtemp()})
            self.assertTrue(m.mount_online())
            self.assertEqual(seen[-1], ("nfsmount", ["locallocks"]))
        finally:
            (C.rc, service.is_mounted, service.set_aside, service.merge_stray, service.time.sleep,
             service.kill_stale_servers, service.force_unmount, service.MOUNT_TYPES) = saved


if __name__ == "__main__":
    unittest.main()
