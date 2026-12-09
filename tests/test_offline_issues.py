"""python3 -m unittest tests/test_offline_issues.py — temp-file filter, cached-copy removal and readable issues.
Runs against a throwaway DRIVEPINNER_ROOT (no service needed)."""
import json, os, sys, tempfile, unittest

ROOT = tempfile.mkdtemp(prefix="dp-unit-")
os.environ["DRIVEPINNER_ROOT"], os.environ["DRIVEPINNER_PORT_BASE"] = ROOT, "7300"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))
import common as C  # noqa: E402
import web  # noqa: E402


class TempFiles(unittest.TestCase):
    def test_temp_and_lock_files(self):
        for p in ("a/report.docx.tmp.4821.a3f9c2", "a/.tmp.123", "a/~$report.docx", "a/.~lock.sheet.ods#",
                  "a/.notes.md.swp", "a/.DS_Store", "a/._photo.jpg", "x.tmp", "~WRL0001.tmp"):
            self.assertTrue(web.TEMP_RE.search(p), p)
        for p in ("a/report.docx", "a/tmp/notes.md", "a/template.tmpl", "a/DS_Store.txt", "a/my._file.txt", "a/x.swp.md"):
            self.assertFalse(web.TEMP_RE.search(p), p)


class DropCached(unittest.TestCase):
    def test_never_drops_dirty_files(self):
        d = {"id": "t", "remote": "t:", "name": "T", "provider": "dropbox", "mount": ROOT + "/mnt"}
        for rel, dirty in (("f/old.txt", False), ("f/edit.txt", True)):
            for base in (C.cache_dir(d), C.meta_dir(d)):
                os.makedirs(os.path.join(base, "f"), exist_ok=True)
            open(os.path.join(C.cache_dir(d), rel), "w").write("x")
            json.dump({"Size": 1, "Dirty": dirty, "Rs": [{"Pos": 0, "Size": 1}]}, open(os.path.join(C.meta_dir(d), rel), "w"))
        self.assertEqual(web.drop_cached(d, ["f/old.txt", "f/edit.txt", "../escape"]), 1)
        self.assertFalse(os.path.exists(os.path.join(C.cache_dir(d), "f/old.txt")))
        self.assertTrue(os.path.exists(os.path.join(C.cache_dir(d), "f/edit.txt")))


class Ignored(unittest.TestCase):
    def test_ignore_unignore_clear(self):
        self.assertEqual(web.set_ignored("d:p", add=["p/a", "p/b"]), 2)
        self.assertEqual(web.ignored("d:p"), {"p/a", "p/b"})
        self.assertEqual(web.set_ignored("d:p", remove=["p/a"]), 1)
        self.assertEqual(web.set_ignored("d:p", clear=True), 0)
        self.assertNotIn("d:p", web.ignored())


class Issues(unittest.TestCase):
    LINE = ('{t} ERROR : Docs/plan.docx: Failed to copy: Post "https://www.googleapis.com/upload/drive/v3/files?alt=json'
            '&fields=id%2Cname&supportsAllDrives=true&uploadType=resumable&upload_id=AB{n}cd": can\'t copy - source file '
            'is being updated (size changed from {n} to {m})')

    def test_urls_shortened_duplicates_collapsed_transient_is_benign(self):
        with open(C.LOG_RCLONE, "w") as f:
            for i in range(3):
                f.write(self.LINE.format(t=f"2026/12/04 10:0{i}:00", n=100 + i, m=200 + i) + "\n")
        errs = web.errors()
        self.assertEqual(len(errs), 1)
        e = errs[0]
        self.assertEqual(e["count"], 3)
        self.assertIn("www.googleapis.com/upload/drive/…", e["message"])
        self.assertNotIn("upload_id", e["message"])
        self.assertNotIn("https://", e["message"])
        self.assertTrue(e["benign"])
        self.assertEqual(e["hint"], "updating")
        self.assertEqual(e["items"], ["Docs/plan.docx"])

    def test_self_healing_messages_are_benign(self):
        with open(C.LOG_RCLONE, "w") as f:
            f.write("2026/12/09 16:58:55 ERROR : Rec/mic.pcm: vfs cache: cached file (46273968) is unexpectedly larger "
                    "than the remote object (0). The cached file is likely corrupted after an unclean shutdown; "
                    "recovering the 0 bytes available from the remote\n"
                    '2026/12/09 16:59:36 ERROR : rc: "core/version": error: failed to read input JSON: read tcp '
                    "127.0.0.1:5572->127.0.0.1:51531: read: socket is not connected\n")
        self.assertEqual({e["hint"] for e in web.errors()}, {"larger", "rcclosed"})

    def test_short_url(self):
        self.assertEqual(web.readable('GET "https://api.dropboxapi.com/2/files/list_folder?x=1": 500'),
                         "GET api.dropboxapi.com/2/files/…: 500")
        self.assertEqual(web.readable("see https://example.com/a"), "see example.com/a")


if __name__ == "__main__":
    unittest.main()
