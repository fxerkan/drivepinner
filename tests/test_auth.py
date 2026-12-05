"""Web UI account: password hashing, sessions, failed-login rate limit, and the HTTP guard (login required from
elsewhere, CSRF still enforced, the Mac's loopback needs no login). Isolated: own DRIVEPINNER_ROOT, no service.
    python3 -m unittest tests/test_auth.py
"""
import json, os, stat, sys, tempfile, threading, time, unittest, urllib.error, urllib.request

ROOT = tempfile.mkdtemp(prefix="dp-auth-")
os.environ["DRIVEPINNER_ROOT"] = ROOT
os.environ.setdefault("DRIVEPINNER_PORT_BASE", "7300")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))
import common as C  # noqa: E402
import auth  # noqa: E402

auth.ACCOUNT_FILE = os.path.join(ROOT, "account.json")
auth.SESSIONS_FILE = os.path.join(ROOT, "sessions.json")


def reset():
    auth.reset(); auth._FAILS.clear()
    for k in ("DRIVEPINNER_USER", "DRIVEPINNER_PASSWORD"):
        os.environ.pop(k, None)


class Hashing(unittest.TestCase):
    def setUp(self):
        reset()

    def test_pbkdf2_record(self):
        auth.setup("admin", "correct horse", "correct horse")
        a = json.load(open(auth.ACCOUNT_FILE))
        self.assertEqual(a["user"], "admin")
        self.assertGreaterEqual(a["iterations"], 200_000)
        self.assertNotIn("correct horse", open(auth.ACCOUNT_FILE).read())
        self.assertEqual(stat.S_IMODE(os.stat(auth.ACCOUNT_FILE).st_mode), 0o600)
        self.assertNotEqual(auth.hash_password("x")["salt"], auth.hash_password("x")["salt"])   # random salt
        self.assertTrue(auth._check(a, "correct horse"))
        self.assertFalse(auth._check(a, "correct horsE"))

    def test_setup_rules(self):
        for args, key in ((("", "longenough", "longenough"), "badUsername"), (("a b", "longenough", "longenough"), "badUsername"),
                          (("u", "short", "short"), "shortPassword"), (("u", "longenough", "longenougX"), "passwordMismatch")):
            with self.assertRaises(C.UserError) as cm:
                auth.setup(*args)
            self.assertEqual(cm.exception.key, key)
        auth.setup("u", "longenough", "longenough")
        with self.assertRaises(C.UserError) as cm:
            auth.setup("other", "longenough", "longenough")
        self.assertEqual(cm.exception.key, "accountExists")

    def test_preseed_from_env(self):
        os.environ.update(DRIVEPINNER_USER="casa", DRIVEPINNER_PASSWORD="preseeded-pw")
        self.assertTrue(auth.exists())
        self.assertEqual(auth.login("casa", "preseeded-pw", "1.2.3.4"), "casa")
        os.environ["DRIVEPINNER_PASSWORD"] = "changed-in-compose"   # an existing account is never overwritten
        auth.preseed()
        self.assertEqual(auth.login("casa", "preseeded-pw", "1.2.3.4"), "casa")


class Sessions(unittest.TestCase):
    def setUp(self):
        reset(); auth.setup("admin", "password-1", "password-1")

    def test_session_lifecycle(self):
        sid = auth.new_session("admin")
        self.assertGreaterEqual(len(sid), 43)                       # 32 random bytes, url-safe base64
        self.assertEqual(auth.session_user(sid), "admin")
        self.assertNotIn(sid, open(auth.SESSIONS_FILE).read())      # only its hash is stored
        self.assertEqual(stat.S_IMODE(os.stat(auth.SESSIONS_FILE).st_mode), 0o600)
        auth.end_session(sid)
        self.assertIsNone(auth.session_user(sid))
        self.assertIsNone(auth.session_user("forged"))

    def test_expiry(self):
        sid = auth.new_session("admin")
        s = json.load(open(auth.SESSIONS_FILE))
        for v in s.values():
            v["exp"] = time.time() - 1
        C.write_json_secret(auth.SESSIONS_FILE, s)
        self.assertIsNone(auth.session_user(sid))
        self.assertIn("Max-Age=2592000", auth.cookie_header("x"))
        for flag in ("HttpOnly", "SameSite=Lax"):
            self.assertIn(flag, auth.cookie_header("x"))

    def test_password_change_ends_other_sessions(self):
        mine, other = auth.new_session("admin"), auth.new_session("admin")
        with self.assertRaises(C.UserError):
            auth.change_password("wrong", "password-2", "password-2", mine)
        auth.change_password("password-1", "password-2", "password-2", mine)
        self.assertEqual(auth.session_user(mine), "admin")
        self.assertIsNone(auth.session_user(other))
        self.assertEqual(auth.login("admin", "password-2", "ip"), "admin")

    def test_reset_forgets_everything(self):
        sid = auth.new_session("admin")
        auth.reset()
        self.assertFalse(auth.exists())
        self.assertIsNone(auth.session_user(sid))


class RateLimit(unittest.TestCase):
    def setUp(self):
        reset(); auth.setup("admin", "password-1", "password-1")

    def test_five_per_minute_generic(self):
        for _ in range(5):
            with self.assertRaises(C.UserError) as cm:
                auth.login("admin", "nope", "10.0.0.9")
            self.assertEqual(cm.exception.key, "badLogin")
        with self.assertRaises(C.UserError) as cm:          # even the right password waits now
            auth.login("admin", "password-1", "10.0.0.9")
        self.assertEqual(cm.exception.key, "tooManyLogins")
        self.assertEqual(auth.login("admin", "password-1", "10.0.0.10"), "admin")   # per IP
        with self.assertRaises(C.UserError) as cm:
            auth.login("nobody", "password-1", "10.0.0.11")  # unknown user: same generic error
        self.assertEqual(cm.exception.key, "badLogin")
        auth._FAILS["10.0.0.9"] = type(auth._FAILS["x"])([time.time() - 61] * 5)
        self.assertEqual(auth.login("admin", "password-1", "10.0.0.9"), "admin")


class HttpGuard(unittest.TestCase):
    """The real handler; 'remote' clients are simulated by making _local() false."""
    @classmethod
    def setUpClass(cls):
        C.CONTAINER = True     # Docker edition: listens on the network, first visit creates the account
        import web
        cls.web = web
        cls.srv = web.ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        cls.port = cls.srv.server_address[1]
        web.PORT = cls.port
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.remote = True
        web.Handler._local = lambda self: not HttpGuard.remote

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()

    def setUp(self):
        reset(); HttpGuard.remote = True

    def req(self, path, body=None, cookie="", token=True, origin=None):
        h = {"Host": f"rpifx.local:{self.port}"}
        if body is not None:
            h["Content-Type"] = "application/json"
            if token:
                h["X-DP-Token"] = self.web.TOKEN
        if origin:
            h["Origin"] = origin
        if cookie:
            h["Cookie"] = cookie
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=None if body is None else json.dumps(body).encode(),
                                   headers=h, method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status, resp.read().decode(), resp.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), e.headers

    def test_first_run_setup_then_login(self):
        code, body, _ = self.req("/")
        self.assertEqual(code, 401)
        self.assertIn('MODE="setup"', body)
        self.assertIn("/logo.svg", body)
        self.assertEqual(self.req("/api/status")[0], 401)
        code, body, h = self.req("/api/auth/setup", {"user": "admin", "password": "password-1", "password2": "password-1"})
        self.assertEqual(code, 200, body)
        cookie = h["Set-Cookie"].split(";")[0]
        self.assertTrue(cookie.startswith("dp_session="))
        self.assertIn("HttpOnly", h["Set-Cookie"]); self.assertIn("SameSite=Lax", h["Set-Cookie"])
        self.assertEqual(self.req("/", cookie=cookie)[0], 200)
        self.assertEqual(self.req("/api/drives", cookie=cookie)[0], 200)
        # a second setup is refused; the page now asks to sign in
        self.assertEqual(self.req("/api/auth/setup", {"user": "x", "password": "password-1", "password2": "password-1"})[0], 400)
        self.assertIn('MODE="login"', self.req("/")[1])
        code, body, h = self.req("/api/auth/login", {"user": "admin", "password": "password-1"})
        self.assertEqual(code, 200)
        c2 = h["Set-Cookie"].split(";")[0]
        self.assertEqual(self.req("/api/auth/logout", {}, cookie=c2)[0], 200)
        self.assertEqual(self.req("/api/drives", cookie=c2)[0], 401)
        self.assertEqual(self.req("/api/drives", cookie=cookie)[0], 200)   # other sessions stay

    def test_csrf_still_enforced(self):
        auth.setup("admin", "password-1", "password-1")
        self.assertEqual(self.req("/api/auth/login", {"user": "admin", "password": "password-1"}, token=False)[0], 403)
        self.assertEqual(self.req("/api/auth/login", {"user": "admin", "password": "password-1"},
                                  origin="http://evil.example")[0], 403)
        cookie = self.req("/api/auth/login", {"user": "admin", "password": "password-1"})[2]["Set-Cookie"].split(";")[0]
        self.assertEqual(self.req("/api/pause", {"paused": False}, cookie=cookie, token=False)[0], 403)

    def test_login_rate_limited_over_http(self):
        auth.setup("admin", "password-1", "password-1")
        codes = [self.req("/api/auth/login", {"user": "admin", "password": "bad"})[0] for _ in range(6)]
        self.assertEqual(codes, [400] * 6)
        code, body, _ = self.req("/api/auth/login", {"user": "admin", "password": "password-1"})
        self.assertEqual(json.loads(body)["msg"], "tooManyLogins")

    def test_token_still_works_as_recovery(self):
        auth.setup("admin", "password-1", "password-1")
        tok = self.web.access_token()
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/drives", headers={"Host": "h:1", "X-DP-Lan": tok})
        self.assertEqual(urllib.request.urlopen(r, timeout=10).status, 200)

    def test_loopback_needs_no_login(self):
        HttpGuard.remote = False
        h = {"Host": f"127.0.0.1:{self.port}"}
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/drives", headers=h)
        self.assertEqual(urllib.request.urlopen(r, timeout=10).status, 200)


class PurgeRemovedDrive(unittest.TestCase):
    def test_history_and_caches_purged(self):
        import cli
        os.makedirs(f"{C.CACHE_ROOT}/web", exist_ok=True)
        rows = [{"t": 1, "drive": "gdrive", "name": "a", "size": 1, "dir": "down"},
                {"t": 2, "drive": "dropbox", "name": "b", "size": 1, "dir": "down"},
                {"t": 3, "drive": "gdrive2", "name": "c", "size": 1, "dir": "up"}]
        open(C.HISTORY, "w").writelines(json.dumps(r) + "\n" for r in rows)
        C.write_json(f"{C.CONF}/ignored.json", {"gdrive:Docs": ["x"], "gdrive2:Y": ["z"]})
        C.write_json(f"{C.CACHE_ROOT}/web/scans.json", {"gdrive:Docs": {}, "dropbox:A": {}})
        C.write_json(f"{C.CACHE_ROOT}/web/about.json", {"gdrive": {}, "dropbox": {}})
        open(f"{C.CACHE_ROOT}/web/index-gdrive.json", "w").write("{}")
        cli.purge_drive_data("gdrive")
        left = [json.loads(l)["drive"] for l in open(C.HISTORY)]
        self.assertEqual(left, ["dropbox", "gdrive2"])
        self.assertEqual(list(C.read_json(f"{C.CONF}/ignored.json", {})), ["gdrive2:Y"])
        self.assertEqual(list(C.read_json(f"{C.CACHE_ROOT}/web/scans.json", {})), ["dropbox:A"])
        self.assertEqual(list(C.read_json(f"{C.CACHE_ROOT}/web/about.json", {})), ["dropbox"])
        self.assertFalse(os.path.exists(f"{C.CACHE_ROOT}/web/index-gdrive.json"))


if __name__ == "__main__":
    unittest.main()
