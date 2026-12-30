"""DRIVEPINNER_FRAME: nobody may show the pages in a frame, unless "same-host" lets pages of the same host name (any
port) do it, as a NAS desktop needs.   python3 -m unittest tests/test_frame.py
"""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))
import web  # noqa: E402


class Frame(unittest.TestCase):
    def setUp(self):
        self.old = web.FRAME_SAME_HOST

    def tearDown(self):
        web.FRAME_SAME_HOST = self.old

    def test_off_by_default(self):
        web.FRAME_SAME_HOST = False
        self.assertEqual(web.frame_ancestors("nas.local:5590"), "'none'")

    def test_same_host_any_port(self):
        web.FRAME_SAME_HOST = True
        self.assertEqual(web.frame_ancestors("NAS.local:5590"), "'self' http://nas.local:* https://nas.local:*")
        self.assertEqual(web.frame_ancestors("192.168.1.5"), "'self' http://192.168.1.5:* https://192.168.1.5:*")
        self.assertEqual(web.frame_ancestors("[fe80::1]:5590"), "'self' http://[fe80::1]:* https://[fe80::1]:*")

    def test_odd_host_header_stays_closed(self):
        web.FRAME_SAME_HOST = True
        for host in ("", "a b", "x;script-src *", "*", "a.com https://evil.example", "a\r\nX: y"):
            self.assertEqual(web.frame_ancestors(host), "'none'", host)


if __name__ == "__main__":
    unittest.main()
