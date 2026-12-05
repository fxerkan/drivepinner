"""Headless (remote browser) sign-in: the pasted redirect is replayed to rclone's loopback server, and every
provider's authorize URL is resolved for a browser that cannot open this machine's 127.0.0.1. No instance or network
needed: a fake local server stands in for `rclone authorize`.   python3 -m unittest tests/test_remote_auth.py
"""
import os, sys, threading, time, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))
import common as C  # noqa: E402
import wizard  # noqa: E402

DROPBOX = "https://www.dropbox.com/oauth2/authorize?client_id=x&redirect_uri=http%3A%2F%2Flocalhost%3A53682%2F&state=abc"
GOOGLE = "https://accounts.google.com/o/oauth2/auth?client_id=x&redirect_uri=http%3A%2F%2F127.0.0.1%3A53682%2F&state=abc"


class FakeRclone(BaseHTTPRequestHandler):
    """/auth?state=... redirects to the provider like rclone does; / records the replayed redirect."""
    seen, target = [], DROPBOX

    def do_GET(self):
        if self.path.startswith("/auth"):
            self.send_response(302); self.send_header("Location", FakeRclone.target); self.end_headers(); return
        FakeRclone.seen.append((self.path, self.headers.get("Host")))
        body = b"<p>Success!</p>"
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class RemoteAuth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), FakeRclone)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.old_port, wizard.AUTH_PORT = wizard.AUTH_PORT, cls.port

    @classmethod
    def tearDownClass(cls):
        wizard.AUTH_PORT = cls.old_port
        cls.srv.shutdown(); cls.srv.server_close()

    def setUp(self):
        FakeRclone.seen.clear()
        self.sid = "test-" + str(time.monotonic_ns())
        with wizard.LOCK:
            wizard.SESS[self.sid] = {"id": self.sid, "type": "dropbox", "proc": None, "state": "waiting", "url": "",
                                     "token": None, "error": "", "code": "", "at": time.time(), "remote": True}

    def tearDown(self):
        with wizard.LOCK:
            wizard.SESS.pop(self.sid, None)

    def test_forward_full_address(self):
        r = wizard.forward(self.sid, "http://localhost:53682/?state=abc&code=4%2F0Ab-x_y")
        self.assertTrue(r["ok"])
        self.assertEqual(FakeRclone.seen, [("/?state=abc&code=4%2F0Ab-x_y", f"127.0.0.1:{self.port}")])

    def test_forward_goes_to_loopback_whatever_host_was_pasted(self):
        wizard.forward(self.sid, "  https://evil.example:9999/steal?code=c1&state=s1  ")
        self.assertEqual(FakeRclone.seen[0][0], "/?code=c1&state=s1")   # path reset to /, host = 127.0.0.1
        self.assertEqual(FakeRclone.seen[0][1], f"127.0.0.1:{self.port}")

    def test_forward_bare_query_and_provider_error(self):
        wizard.forward(self.sid, "?code=c2&state=s2")
        wizard.forward(self.sid, "localhost:53682/?error=access_denied&state=s3")
        self.assertEqual([p for p, _ in FakeRclone.seen], ["/?code=c2&state=s2", "/?error=access_denied&state=s3"])

    def test_forward_rejects_other_text(self):
        for bad in ("", "hello", "http://localhost:53682/", "http://localhost:53682/?code=x", "?state=only"):
            with self.assertRaises(C.UserError, msg=bad):
                wizard.forward(self.sid, bad)
        self.assertEqual(FakeRclone.seen, [])

    def test_forward_google_127_form_and_variants(self):
        wizard.SESS[self.sid]["expect"] = "st8"
        wizard.forward(self.sid, "http://127.0.0.1:53682/?state=st8&code=4/0Ab-x&scope=https://www.googleapis.com/auth/drive")
        wizard.forward(self.sid, "127.0.0.1:53682/?state=st8&code=c3")            # copied without http://
        wizard.forward(self.sid, "http://127.0.0.1:53682/?state=st8\n&code=c4")   # wrapped over two lines on a phone
        wizard.forward(self.sid, "4/0AbCdEfGh-ij_kl")                              # only the code: state is added
        wizard.forward(self.sid, "http://localhost:53682/?code=c5")                # no state: this sign-in's state
        self.assertEqual([p for p, _ in FakeRclone.seen], [
            "/?state=st8&code=4/0Ab-x&scope=https://www.googleapis.com/auth/drive", "/?state=st8&code=c3",
            "/?state=st8&code=c4", "/?state=st8&code=4%2F0AbCdEfGh-ij_kl", "/?code=c5&state=st8"])
        self.assertTrue(all(h == f"127.0.0.1:{self.port}" for _, h in FakeRclone.seen))

    def test_forward_specific_errors(self):
        wizard.SESS[self.sid]["expect"] = "new"
        for text, key in (("http://127.0.0.1:53682/?state=old&code=c", "staleRedirect"),
                          ("http://127.0.0.1:53682/?state=new", "noCode"),
                          ("http://127.0.0.1:53682/", "badRedirect"), ("hello", "badRedirect")):
            with self.assertRaises(C.UserError, msg=text) as cm:
                wizard.forward(self.sid, text)
            self.assertEqual(cm.exception.key, key, text)
        self.assertEqual(FakeRclone.seen, [])

    def test_url_facts(self):
        self.assertEqual(wizard._url_facts(GOOGLE), ("abc", "127.0.0.1:53682"))
        self.assertEqual(wizard._url_facts(DROPBOX), ("abc", "localhost:53682"))

    def test_forward_needs_a_waiting_session(self):
        wizard.SESS[self.sid]["state"] = "done"
        with self.assertRaises(C.UserError):
            wizard.forward(self.sid, "?code=a&state=b")
        with self.assertRaises(LookupError):
            wizard.forward("no-such-session", "?code=a&state=b")

    def test_provider_url_resolved_for_remote_browser(self):
        local = f"http://127.0.0.1:{self.port}/auth?state=abc"
        FakeRclone.target = DROPBOX
        self.assertEqual(wizard.provider_url(local, "dropbox"), local)                  # Mac: the local link works
        self.assertEqual(wizard.provider_url(local, "dropbox", remote=True), DROPBOX)   # remote: provider's URL
        FakeRclone.target = GOOGLE
        g = wizard.provider_url(local, "drive", pick=False, remote=True)
        self.assertEqual(g, GOOGLE)
        self.assertIn("prompt=select_account", wizard.provider_url(local, "drive", pick=True, remote=True))


if __name__ == "__main__":
    unittest.main()
