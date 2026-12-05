"""python3 -m unittest tests/test_syncjobs.py — sync job rules that need no cloud: validation, schedule, offline skip.

Runs in a throwaway DRIVEPINNER_ROOT with two fake drives; rclone is never called (C.rc raises if it is).
"""
import json, os, sys, tempfile, time, unittest

ROOT = tempfile.mkdtemp(prefix="dp-sync-")
os.environ["DRIVEPINNER_ROOT"] = ROOT
os.environ["DRIVEPINNER_PORT_BASE"] = "7900"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))
import common as C  # noqa: E402
import syncjobs as S  # noqa: E402

with open(C.DRIVES_FILE, "w") as f:
    json.dump([{"id": "a", "remote": "x:", "name": "Alpha", "provider": "dropbox", "mount": f"{ROOT}/a"},
               {"id": "b", "remote": "y:", "name": "Beta", "provider": "drive", "mount": f"{ROOT}/b"}], f)


def no_rc(*a, **k):
    raise AssertionError("rclone must not be called")


class SyncJobs(unittest.TestCase):
    def setUp(self):
        S.save([])
        C.rc = no_rc

    def test_validation(self):
        for bad in ({"src": "a:p", "dst": "a:p"}, {"src": "a:p", "dst": "a:p/q"}, {"src": "a:", "dst": "a:q"},
                    {"src": "zz:p", "dst": "a:q"}, {"src": "a:p", "dst": "b:q", "mode": "nope"},
                    {"src": "a:p", "dst": "b:q", "time": "25:00"}, {"src": "a:../x", "dst": "b:q"}):
            with self.assertRaises(ValueError, msg=bad):
                S.upsert(bad)
        j = S.upsert({"src": "a:p", "dst": "b:q", "mode": "sync", "every": "weekly", "weekday": 2, "time": "04:05"})
        self.assertEqual((j["mode"], j["every"], j["weekday"], j["time"]), ("sync", "weekly", 2, "04:05"))
        self.assertEqual(j["maxDelete"], C.settings()["maxDelete"])
        j2 = S.upsert({"id": j["id"], "maxDelete": 3})
        self.assertEqual((j2["src"], j2["maxDelete"]), ("a:p", 3))

    def test_schedule(self):
        now = time.mktime((2026, 12, 4, 10, 30, 0, 0, 0, -1))  # Friday 10:30
        j = {"every": "daily", "time": "03:00", "enabled": True, "created": now - 86400 * 3}
        self.assertTrue(S.due(j, now))
        j["lastRun"] = time.mktime((2026, 12, 4, 3, 0, 5, 0, 0, -1))
        self.assertFalse(S.due(j, now))
        self.assertEqual(time.localtime(S.next_run(j, now))[2:5], (5, 3, 0))
        h = {"every": "hourly", "time": "00:15", "enabled": True, "created": now - 60, "lastRun": 0}
        self.assertFalse(S.due(h, now))                  # the 10:15 slot was before the job was made (10:29)
        h["created"] = now - 3600
        self.assertTrue(S.due(h, now))
        self.assertEqual(time.localtime(S.next_run(h, now))[3:5], (11, 15))
        w = {"every": "weekly", "weekday": 0, "time": "09:00", "enabled": True, "created": now - 86400}
        self.assertFalse(S.due(w, now))                  # last Monday 09:00 was before the job existed
        self.assertEqual(time.localtime(S.next_run(w, now))[2:5], (7, 9, 0))
        self.assertFalse(S.due({"every": "off", "time": "03:00", "created": 0}, now))
        self.assertFalse(S.due(dict(j, enabled=False, lastRun=0), now))

    def test_offline_drive_is_skipped_without_rclone(self):
        j = S.upsert({"src": "a:p", "dst": "b:q", "mode": "copy"})
        real = C.state
        C.state = lambda: {"a": {"mode": "online"}, "b": {"mode": "offline"}}
        try:
            r = S.execute(j["id"], trigger="schedule")
        finally:
            C.state = real
        self.assertEqual((r["status"], r["msg"]), ("skipped", "syncOffline"))
        self.assertIn("Beta", r["error"])
        self.assertEqual(S.history(j["id"], 1)[0]["status"], "skipped")


if __name__ == "__main__":
    unittest.main()
