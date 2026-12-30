"""Provider rate limits are transient: the service keeps the drive "connecting" and retries the cloud mount with
backoff instead of switching it to the offline view or an error (no rclone, no mounts: the mount calls are faked)."""
import os, sys, tempfile, unittest

os.environ.setdefault("DRIVEPINNER_ROOT", tempfile.mkdtemp(prefix="dp-transient-"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))
import common as C  # noqa: E402
import service  # noqa: E402

GOOGLE_429 = ("mount: couldn't find root directory ID: googleapi: Error 403: Quota exceeded for quota metric 'Queries' "
              "and limit 'Previous quota: Requests per minute' of service 'drive.googleapis.com' for consumer "
              "'project_number:202264815644'.\nDetails:\n[\n  {\n    \"@type\": \"type.googleapis.com/google.rpc.ErrorInfo\"\n"
              "  }\n]\n, rateLimitExceeded")


class Kinds(unittest.TestCase):
    def test_error_kinds(self):
        cases = {GOOGLE_429: "rateLimit",
                 "googleapi: Error 403: User rate limit exceeded., userRateLimitExceeded": "rateLimit",
                 "HTTP error 429 (429 Too Many Requests)": "rateLimit",
                 "googleapi: Error 403: The user's Drive storage quota has been exceeded., storageQuotaExceeded": "storageFull",
                 "oauth2: cannot fetch token: 400 Bad Request Response: {\"error\": \"invalid_grant\"}": "auth",
                 "googleapi: Error 401: Request had invalid authentication credentials. Expected OAuth 2 access "
                 "token\nMore details:\nReason: authError, Message: Invalid Credentials": "authRetry",
                 "WebDAV: 401 Unauthorized": "auth",
                 "googleapi: Error 403: Insufficient Permission, insufficientPermissions forbidden": "forbidden",
                 "dial tcp: lookup www.googleapis.com: no such host": "network",
                 "no connection to www.googleapis.com": "network",
                 "something else": "other", "": ""}
        for text, kind in cases.items():
            self.assertEqual(C.error_kind(text), kind, text)
        self.assertTrue(C.transient(GOOGLE_429))
        self.assertFalse(C.transient("invalid_grant"))

    def test_backoff(self):
        self.assertEqual([C.backoff(n) for n in range(1, 8)], [15, 30, 60, 120, 240, 300, 300])


class Retry(unittest.TestCase):
    def setUp(self):
        self.m = service.DriveMount({"id": "t", "remote": "gdrive:", "name": "T", "provider": "drive",
                                     "mount": os.path.join(tempfile.gettempdir(), "dp-transient-t")})
        self.calls = {"online": 0, "offline": 0}
        self.results = []

        def mount_online():
            self.calls["online"] += 1
            ok, err = self.results.pop(0)
            if ok:
                self.m.set("online", "")
                return True
            self.m.error = err
            return False

        def mount_offline(reason):
            self.calls["offline"] += 1
            self.m.set("offline", reason)

        self.m.mount_online, self.m.mount_offline = mount_online, mount_offline
        self.m.stop_offline = lambda: None
        self._reach = service.reachable
        service.reachable = lambda d: True
        self.now = [1000.0]
        self._time = service.time.time
        service.time.time = lambda: self.now[0]

    def tearDown(self):
        service.reachable = self._reach
        service.time.time = self._time

    def test_rate_limit_retries_with_backoff_then_online(self):
        self.results = [(False, GOOGLE_429), (False, GOOGLE_429), (True, "")]
        self.assertFalse(self.m.go_online())
        snap = self.m.snapshot()
        self.assertEqual(snap["mode"], "connecting")           # not offline, not error
        self.assertEqual(snap["retryAt"], 1015)
        self.assertEqual(self.calls["offline"], 0)
        self.now[0] += 10; self.m.tick()
        self.assertEqual(self.calls["online"], 1)               # still waiting
        self.now[0] += 6; self.m.tick()                          # 16 s later: second try fails, waits 30 s
        self.assertEqual((self.calls["online"], self.m.snapshot()["retryAt"]), (2, 1046))
        self.now[0] += 31; self.m.tick()
        self.assertEqual((self.calls["online"], self.m.mode, self.m.tries), (3, "online", 0))
        self.assertNotIn("retryAt", self.m.snapshot())

    def test_other_errors_still_use_the_offline_view(self):
        self.results = [(False, "oauth2: cannot fetch token: invalid_grant")]
        self.assertFalse(self.m.go_online())
        self.assertEqual((self.m.mode, self.calls["offline"], self.m.retry_at), ("offline", 1, 0.0))


if __name__ == "__main__":
    unittest.main()
