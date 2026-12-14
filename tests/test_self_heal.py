"""python3 -m unittest tests/test_self_heal.py — issue levels, auto-resolve, missing-file recheck, retry backoff and
pages. Runs against a throwaway DRIVEPINNER_ROOT (no service needed)."""
import json, os, sys, tempfile, time, unittest

ROOT = tempfile.mkdtemp(prefix="dp-heal-")
os.environ["DRIVEPINNER_ROOT"], os.environ["DRIVEPINNER_PORT_BASE"] = ROOT, "7400"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))
import cli  # noqa: E402
import common as C  # noqa: E402
import web  # noqa: E402

D = {"id": "t", "remote": "t:", "name": "T", "provider": "drive", "mount": ROOT + "/mnt"}
C.save_drives([D])
C.write_json(C.STATE_FILE, {"t": {"mode": "online"}})
C.add_line(C.PINS, "t:p")


def put(base, rel, text):
    f = os.path.join(base, rel)
    os.makedirs(os.path.dirname(f), exist_ok=True)
    open(f, "w").write(text)


def cached(rel, body, dirty=False):
    put(C.cache_dir(D), rel, body)
    put(C.meta_dir(D), rel, json.dumps({"Size": len(body), "Dirty": dirty, "Rs": [{"Pos": 0, "Size": len(body)}]}))


def ago(sec, sep="/"):
    return time.strftime(f"%Y{sep}%m{sep}%d %H:%M:%S", time.localtime(time.time() - sec))


class Issues(unittest.TestCase):
    def setUp(self):
        open(C.LOG_RCLONE, "w").close(); open(C.LOG_APP, "w").close()
        web.SCANS.clear()

    def issue(self, text, sec=60):
        open(C.LOG_RCLONE, "w").write(f"{ago(sec)} ERROR : {text}\n")
        return web.errors()[0]

    def test_levels(self):
        e = self.issue("IO error: couldn't list files: invalidRequest: invalidResourceId: ObjectHandle is Invalid")
        self.assertEqual((e["hint"], e["alert"]), ("vault", False))
        e = self.issue("p/a.txt: vfs reader: failed to write to cache file: 500 backend error")
        self.assertEqual((e["level"], e["alert"]), ("warning", False))
        e = self.issue("x: couldn't fetch token: invalid_grant")
        self.assertEqual((e["level"], e["alert"]), ("critical", True))
        e = self.issue("x: couldn't fetch token: invalid_grant", 2 * 86400)
        self.assertEqual((e["hint"], e["alert"]), ("expired", False))
        json.dumps(web.errors())  # goes into /api/status

    def test_warnings_alert_when_chosen(self):
        C.save_settings({"alertLevel": "warning"})
        try:
            self.assertTrue(self.issue("p/a.txt: 500 backend error")["alert"])
        finally:
            C.save_settings({"alertLevel": "critical"})

    def test_upload_errors_follow_the_file(self):
        cached("p/up.txt", "abc")
        self.assertEqual(self.issue("p/up.txt: Failed to copy: 500 backend error")["hint"], "uploaded")
        cached("p/up.txt", "abc", dirty=True)
        self.assertEqual(self.issue("p/up.txt: Failed to copy: 500 backend error")["level"], "warning")
        self.assertEqual(self.issue("p/up.txt: Failed to copy: 500 backend error", 2 * 3600)["level"], "critical")

    def test_download_failure_resolves(self):
        open(C.LOG_APP, "w").write(f"{ago(60, '-')} ERROR download failed under t:p\n")
        self.assertFalse(web.errors()[0]["benign"])
        web.SCANS["t:p"] = {"scannedAt": time.time(), "missingCount": 0}
        self.assertEqual(web.errors()[0]["hint"], "downloaded")


class Missing(unittest.TestCase):
    def setUp(self):
        self.cloud, self.rc = {}, C.rc
        web.HEAL.clear(); web.SCANS.clear()

        def rc(cmd, timeout=0, **kw):
            if cmd == "operations/stat":
                rel = kw["remote"]
                return {"item": {"Path": rel, "IsDir": rel == "p", "Size": self.cloud.get(rel, 0)}
                        if rel == "p" or rel in self.cloud else None}
            if cmd == "operations/list":
                return {"list": [{"Path": p, "Size": n} for p, n in self.listing]}
            return {}
        C.rc = rc

    def tearDown(self):
        C.rc = self.rc

    def test_edited_during_the_scan_is_not_missing(self):
        put(D["mount"], "p/edit.txt", "newer"); cached("p/edit.txt", "newer")
        self.listing, self.cloud = [("p/edit.txt", 3)], {"p/edit.txt": 5}
        info = web.settle(D, web.scan_pin("t:p"))
        self.assertEqual((info["missingCount"], info["okFiles"], info["missing"]), (0, 1, []))

    def test_really_older_copy_stays_missing(self):
        put(D["mount"], "p/old.txt", "old"); cached("p/old.txt", "old")
        self.listing, self.cloud = [("p/old.txt", 9)], {"p/old.txt": 9}
        self.assertEqual(web.settle(D, web.scan_pin("t:p"))["missing"][0]["state"], "stale")

    def test_same_named_twin_is_unreachable_not_missing(self):
        put(D["mount"], "p/twin.txt", "one"); cached("p/twin.txt", "one")
        self.listing = [("p/twin.txt", 9), ("p/twin.txt", 3)]
        info = web.scan_pin("t:p")
        self.assertEqual((info["files"], info["okFiles"], info["missingCount"], info["hiddenCount"]), (1, 1, 0, 1))

    def test_heal_backs_off_and_flags(self):
        put(D["mount"], "p/none.txt", "data")  # readable, but nothing fills the cache here: every try "fails"
        self.listing = [("p/none.txt", 4)]
        info = web.scan_pin("t:p")
        for n in range(1, web.HEAL_TRIES + 1):
            web.heal(D, "t:p", info)
            self.assertEqual(info["missing"][0]["tries"], n)
            web.heal(D, "t:p", info)  # not due yet
            self.assertEqual(info["missing"][0]["tries"], n)
            self.assertEqual(web.pin_info("t:p", set())["stuckCount"], int(n >= web.HEAL_TRIES))
            web.HEAL["t:p/none.txt"] = (n, 0)
        cached("p/none.txt", "data")
        web.heal(D, "t:p", info)
        self.assertEqual((info["missingCount"], info["okFiles"], web.HEAL), (0, 1, {}))

    def test_pages(self):
        web.SCANS["t:p"] = {"missing": [{"path": f"p/{i}", "size": 1, "state": "none"} for i in range(45)]}
        self.assertEqual([len(web.missing_page("t:p", n)["items"]) for n in (0, 1, 2)], [20, 20, 5])
        self.assertEqual(web.missing_page("t:p", 99)["page"], 2)
        self.assertEqual(web.missing_page("t:other", 0), {"items": [], "page": 0, "pages": 1})


class Names(unittest.TestCase):
    def test_leftover_temp_files(self):
        for p in ("a/.task-360 - x.md.gtNRqC", "a/.!21577!00.md", "a/c.cpython-315.pyc.4335775600"):
            self.assertTrue(web.TEMP_RE.search(p), p)
        for p in ("a/.eslintrc.config.backup", "a/.cursorrules.txt", "a/notes.v1.Report", "a/.env.Xy12Zq"):
            self.assertFalse(web.TEMP_RE.search(p), p)


class Prune(unittest.TestCase):
    def test_unreadable_dirs(self):
        vault = ("2026/12/14 08:56:48 ERROR : Kişisel Kasa: error listing: couldn't list files: x\n"
                 "2026/12/14 08:56:50 ERROR : Attempt 1/3 failed with 2 errors and: couldn't list files: x\n")
        self.assertEqual(cli.unreadable_dirs(vault), {"Kişisel Kasa"})
        self.assertIsNone(cli.unreadable_dirs(vault + "2026/12/14 08:56:50 ERROR : error listing: no such host\n"))
        self.assertIsNone(cli.unreadable_dirs("Failed to create file system"))


if __name__ == "__main__":
    unittest.main()
