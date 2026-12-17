"""python3 -m unittest tests/test_organize.py — Organize planner rules (pure; rclone is never called)."""
import os, sys, tempfile, unittest

os.environ["DRIVEPINNER_ROOT"] = tempfile.mkdtemp(prefix="dp-org-")
os.environ["DRIVEPINNER_PORT_BASE"] = "7950"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))
import common as C  # noqa: E402
import organize as O  # noqa: E402

T = "2020-01-01T00:00:00"


class Planner(unittest.TestCase):
    def test_norm_folder(self):
        for n in ("Photos", "Photos (1)", "Copy of Photos", "photos - kopya", "Photos copy 2"):
            self.assertEqual(O.norm_folder(n), "photos", n)
        self.assertEqual(O.norm_folder("2024"), "2024")
        self.assertNotEqual(O.norm_folder("Project 2"), O.norm_folder("Project 1"))

    def test_plan(self):
        files = {"g": [["a.jpg", 10, T, ""], ["b.png", 20, T, ""], ["c.heic", 5, T, ""], ["note.pdf", 7, T, ""],
                       ["Pictures/old.jpg", 1, T, ""], ["Downloads/x.jpg", 3, T, ""],
                       ["Work/r.docx", 4, T, ""], ["Work (1)/s.docx", 2, T, ""], ["Work (1)/r.docx", 9, T, ""],
                       [".DS_Store", 1, T, ""], ["big.mov", 200 << 20, T, ""]]}
        dupes = [{"match": "hash", "size": 10, "waste": 10, "items": [
            {"key": "g:a.jpg", "drive": "g", "path": "a.jpg", "mtime": T},
            {"key": "g:Pictures/dup/a.jpg", "drive": "g", "path": "Pictures/dup/a.jpg", "mtime": T}]}]
        p = O.build(files, dupes, {"g": [".DS_Store"]}, now=2e9)
        by = {}
        for s in p["suggestions"]:
            by.setdefault(s["kind"], []).append(s)
        sort = by["sort"][0]  # 3 root images + 1 in Downloads -> existing "Pictures" folder; 1 pdf is below MIN_SORT
        self.assertEqual((sort["dest"], sort["files"], sort["newFolder"]), ("Pictures", 4, False))
        self.assertEqual(len(by["sort"]), 1)
        m = by["merge"][0]  # "Work (1)" holds more files, so "Work" merges into it; r.docx differs in size -> conflict
        self.assertEqual((m["dest"], m["src"], m["conflicts"], m["select"]), ("Work (1)", "g:Work", 1, False))
        self.assertEqual(by["junk"][0]["keys"], ["g:.DS_Store"])
        d = by["dup"][0]
        self.assertEqual((d["keep"], d["keys"], d["select"]), ("g:a.jpg", ["g:Pictures/dup/a.jpg"], False))  # which copy stays is the user's choice
        self.assertEqual(p["before"]["dupWaste"], 10)
        self.assertIn({"k": "oldLarge", "n": 1, "bytes": 200 << 20}, p["insights"])
        self.assertEqual([s["kind"] for s in p["suggestions"] if s["select"]], ["junk"])  # only system junk is ticked
        # ids do not depend on the order of the plan: a tick stays on its suggestion after a refresh
        less = O.build({"g": files["g"][4:]}, dupes, {"g": [".DS_Store"]}, now=2e9)
        ids = {s["keys"][0]: s["id"] for s in p["suggestions"]}
        self.assertTrue(all(ids.get(s["keys"][0]) == s["id"] for s in less["suggestions"] if s["kind"] in ("dup", "junk", "merge")))

    def test_junk_is_split_by_type_and_folder(self):
        paths = [".DS_Store", "~$a.docx", "A/B/x.txt", "A/B/y.txt", "A/B/c/z.txt", "C/one.md", "D/two.md"]
        p = O.build({"g": [[x, 0, T, ""] for x in paths]}, [], {"g": paths}, now=2e9)
        self.assertEqual([(s["junk"], s["folder"], s["files"], s["select"]) for s in p["suggestions"] if s["kind"] == "junk"],
                         [("system", "", 1, True), ("lock", "", 1, False), ("empty", "A/B", 3, False), ("empty", None, 2, False)])
        kind = O.ops.junk_kind
        self.assertEqual([kind("pkg/__init__.py", 0), kind("x/.gitkeep", 0), kind("x/a.py", 0), kind("x/a.py", 3)], ["", "", "empty", ""])

    def test_choices_only_pick_from_the_plan(self):
        g = {"id": "d1", "match": "hash", "size": 5, "waste": 10, "items": [
            {"key": f"g:{n}", "drive": "g", "path": n, "size": 5, "mtime": T} for n in ("a", "b", "c")]}
        s = O.dup_suggestion(g)
        c = O.chosen_form(s, {"keep": {"d1": "g:b"}, "dup": "move"})
        self.assertEqual((c["keep"], c["keys"], c["files"], c["op"]), ("g:b", ["g:a", "g:c"], 2, "setaside"))
        self.assertEqual(s["keep"], "g:a")  # the plan itself is not changed
        with self.assertRaises(ValueError):
            O.chosen_form(s, {"keep": {"d1": "g:else"}})
        m = {"id": "s1", "kind": "sort", "op": "move", "dest": "Images", "keys": ["g:a", "g:b"], "files": 2}
        c = O.chosen_form(m, {"skip": ["g:a", "g:zzz"], "dest": {"s1": "My/Pics"}})
        self.assertEqual((c["keys"], c["files"], c["dest"]), (["g:b"], 1, "My/Pics"))
        with self.assertRaises(ValueError):
            O.chosen_form(m, {"dest": {"s1": "../x"}})


class Duplicates(unittest.TestCase):
    def setUp(self):
        self.old = C.drives, C.drive, O.ops.DUP_IGNORED
        C.drives = lambda *a: [{"id": "g", "remote": "g:"}]
        O.ops.DUP_IGNORED = os.path.join(tempfile.mkdtemp(), "ign.json")

    def tearDown(self):
        C.drives, C.drive, O.ops.DUP_IGNORED = self.old
        O.ops.INDEX.pop("g", None); O.ops._DUPES["sig"] = None

    def find(self, files, **k):
        O.ops.INDEX["g"] = {"at": 1, "complete": True, "truncated": "", "folders": 1, "bytes": 1, "root": "", "files": files}
        O.ops._DUPES["sig"] = None
        return O.ops.duplicates(50, **k)

    def test_folders_twins_and_hiding(self):
        files = [["A/x", 3, T, "md5:1"], ["A/s/y", 4, T, "md5:2"], ["B/A2/x", 3, T, "md5:1"], ["B/A2/s/y", 4, T, "md5:2"],
                 ["p.jpg", 9, T, "md5:3"], ["Q/p.jpg", 9, T, "md5:3"], ["_Duplicates/p.jpg", 9, T, "md5:3"],
                 ["twin", 5, T, "md5:4"], ["twin", 5, T, "md5:4"], ["R/twin", 5, T, "md5:4"]]
        r = self.find(files)
        got = [(g["isDir"], [e["path"] for e in g["items"]], g["waste"]) for g in r["groups"]]
        # one group for the whole folder (not its files), set-aside copies and same-name twins left out
        self.assertEqual(got, [(False, ["p.jpg", "Q/p.jpg"], 9), (True, ["A", "B/A2"], 7)])
        self.assertEqual(len(O.ops.duplicates(50, q="b/a2")["groups"]), 1)
        self.assertEqual(len(O.ops.duplicates(50, only="image")["groups"]), 1)
        O.ops.ignore_duplicates(r["groups"][0]["id"])
        r = O.ops.duplicates(50)
        self.assertEqual((len(r["groups"]), r["hidden"]), (1, 1))
        O.ops.ignore_duplicates("", False)
        self.assertEqual(O.ops.duplicates(50)["hidden"], 0)
        # one more or a changed file: not the same folder
        files[3] = ["B/A2/s/y", 4, T, "md5:9"]
        self.assertFalse(any(g["isDir"] for g in self.find(files)["groups"]))

    def test_deletes_preselected_within_cap(self):
        files = {"g": [[f"j{i}.tmp", 0, T, ""] for i in range(5)]}
        dupes = [{"match": "hash", "size": 9, "waste": 9 * w, "items": [
            {"key": f"g:{w}/a{k}", "drive": "g", "path": f"{w}/a{k}", "mtime": T} for k in range(w + 1)]} for w in (1, 2, 3)]
        p = O.build(files, dupes, {"g": [f"j{i}.tmp" for i in range(5)]}, now=2e9, cap=3)
        junk = [s for s in p["suggestions"] if s["kind"] == "junk"]
        self.assertEqual([s["files"] for s in junk], [3, 2])  # batches of the cap
        sel = sum(s["files"] for s in p["suggestions"] if s["select"] and s["op"] == "delete")
        self.assertLessEqual(sel, 3)
        self.assertEqual(O.norm_folder("Chat (646)"), "chat (646)")

    def test_ai_summary_has_no_contents(self):
        s = O.ai_summary("g", [["a.jpg", 1, T, "md5:x"], ["A/B/c.txt", 2, T, ""]])
        self.assertEqual(s["looseFiles"], ["a.jpg"])
        self.assertEqual(s["folders"], [["A/B", 1, 2]])

    def test_apply_needs_plan_and_exact_count(self):
        O.PLAN.clear()
        with self.assertRaises(ValueError):
            O.apply(["s0"], 1)
        O.PLAN["suggestions"] = {"s0": {"id": "s0", "op": "delete", "files": 2, "drive": "g", "kind": "junk", "keys": []}}
        with self.assertRaises(ValueError):
            O.apply(["s0"], 1)  # count mismatch -> selection changed



class ApplyOnDisk(unittest.TestCase):
    """apply() + undo() against a fake rc that works on a temp folder (moves, merge without overwrite, delete)."""
    def setUp(self):
        import json, shutil, ops
        self.root = tempfile.mkdtemp(prefix="dp-org-fs-")
        old = open(C.DRIVES_FILE).read() if os.path.exists(C.DRIVES_FILE) else None
        saved = (C.rc, ops.need_online, ops._vfs_refresh)

        def restore():  # other test modules share this process (and DRIVEPINNER_ROOT)
            C.rc, ops.need_online, ops._vfs_refresh = saved
            ops.INDEX.pop("g", None)
            if old is None:
                os.remove(C.DRIVES_FILE)
            else:
                open(C.DRIVES_FILE, "w").write(old)
        self.addCleanup(restore)
        for rel, body in {"a.jpg": "A", "b.jpg": "B", "c.jpg": "C", "junk.tmp": "", "W/r.txt": "1", "W (1)/r.txt": "22", "W (1)/s.txt": "3"}.items():
            os.makedirs(os.path.dirname(os.path.join(self.root, rel)) or self.root, exist_ok=True)
            open(os.path.join(self.root, rel), "w").write(body)
        with open(C.DRIVES_FILE, "w") as f:
            json.dump([{"id": "g", "remote": "g:", "name": "G", "provider": "drive", "mount": self.root + "-m"}], f)
        P = lambda fs, rel="": os.path.join(self.root, fs.split(":", 1)[1].strip("/"), rel)

        md5 = lambda p: __import__("hashlib").md5(open(p, "rb").read()).hexdigest()

        def rc(cmd, timeout=0, **k):
            if cmd == "operations/mkdir":
                os.makedirs(P(k["fs"], k["remote"]), exist_ok=True)
            elif cmd == "operations/stat":
                p = P(k["fs"], k["remote"])
                if not os.path.exists(p):
                    return {"item": None}
                if os.path.isdir(p):
                    return {"item": {"IsDir": True}}
                return {"item": {"IsDir": False, "Size": os.path.getsize(p), "ModTime": T, "Hashes": {"md5": md5(p)}}}
            elif cmd == "operations/list":
                base = P(k["fs"], k["remote"])
                return {"list": [{"Path": os.path.relpath(os.path.join(dp, n), self.root), "Size": os.path.getsize(os.path.join(dp, n)),
                                  "Hashes": {"md5": md5(os.path.join(dp, n))}} for dp, _, fs in os.walk(base) for n in fs]}
            elif cmd == "operations/purge":
                shutil.rmtree(P(k["fs"], k["remote"]))
            elif cmd == "operations/movefile":
                os.makedirs(os.path.dirname(P(k["dstFs"], k["dstRemote"])), exist_ok=True)
                os.rename(P(k["srcFs"], k["srcRemote"]), P(k["dstFs"], k["dstRemote"]))
            elif cmd == "operations/deletefile":
                os.remove(P(k["fs"], k["remote"]))
            elif cmd == "sync/move":
                src, dst = P(k["srcFs"]), P(k["dstFs"])
                for dp, _, fs in os.walk(src):
                    for n in fs:
                        t = os.path.join(dst, os.path.relpath(os.path.join(dp, n), src))
                        if os.path.exists(t) and k.get("_config", {}).get("IgnoreExisting"):
                            continue
                        os.makedirs(os.path.dirname(t), exist_ok=True); os.replace(os.path.join(dp, n), t)
                if not any(fs for _, _, fs in os.walk(src)):
                    shutil.rmtree(src)  # like rclone with deleteEmptySrcDirs
            elif cmd == "operations/rmdirs":
                p = P(k["fs"], k["remote"])
                if not os.path.exists(p):
                    raise RuntimeError("failed to remove directories: no such file or directory")
                for dp, _, _ in sorted(os.walk(p), key=lambda x: -len(x[0])):
                    try: os.rmdir(dp)
                    except OSError: pass
            return {}
        C.rc = rc
        ops.need_online = lambda *a: None
        ops._vfs_refresh = lambda *a: None
        files = []
        for dp, _, fs in os.walk(self.root):
            for n in fs:
                rel = os.path.relpath(os.path.join(dp, n), self.root)
                files.append([rel, os.path.getsize(os.path.join(dp, n)), T, ""])
        ops.INDEX["g"] = {"files": files}
        self.ops = ops

    def wait(self, j):
        for _ in range(100):
            if self.ops.job(j["id"])["status"] != "running":
                return self.ops.job(j["id"])
            import time; time.sleep(0.05)

    def put(self, rel, body):
        os.makedirs(os.path.dirname(os.path.join(self.root, rel)), exist_ok=True)
        with open(os.path.join(self.root, rel), "w") as f:
            f.write(body)

    def has(self, rel):
        return os.path.exists(os.path.join(self.root, rel))

    def dup(self, i, *paths, files=1):
        s = O.dup_suggestion({"id": i, "match": "hash", "size": 1, "waste": 1, "isDir": files > 1, "items": [
            {"key": "g:" + p, "drive": "g", "path": p, "size": 1, "mtime": T, "files": files} for p in paths]})
        O.PLAN["suggestions"][i] = s

    def test_copies_are_compared_again_before_a_delete(self):
        O.PLAN.clear(); O.PLAN["suggestions"] = {}
        for rel, body in {"D/1": "same", "D/2": "same", "E/1": "old", "E/2": "new", "F/2": "x", "G/1/a": "1", "G/1/b": "2",
                          "G/2/a": "1", "G/2/b": "2", "H/1/a": "1", "H/1/b": "2", "H/2/a": "1", "H/2/b": "2", "H/2/extra": "3"}.items():
            self.put(rel, body)
        self.dup("d1", "D/1", "D/2"); self.dup("d2", "E/1", "E/2"); self.dup("d3", "F/1", "F/2")
        self.dup("d4", "G/1", "G/2", files=2); self.dup("d5", "H/1", "H/2", files=2)
        j = self.wait(O.apply(["d1", "d2", "d3", "d4", "d5"], 7, {"keep": {"d1": "g:D/2"}}))
        self.assertFalse(self.has("D/1")); self.assertTrue(self.has("D/2"))   # the copy the user picked stays
        self.assertTrue(self.has("E/1") and self.has("E/2"))                  # changed since the scan
        self.assertTrue(self.has("F/2"))                                      # the copy to keep is gone: never delete the last one
        self.assertTrue(self.has("G/1/a")); self.assertFalse(self.has("G/2"))
        self.assertTrue(self.has("H/2/extra"))                                # the folder got a new file
        self.assertEqual((j["result"]["done"], j["result"]["skipped"]), (3, 3))

    def test_set_aside_and_undo(self):
        O.PLAN.clear(); O.PLAN["suggestions"] = {}
        for rel in ("D/1", "D/2", "G/1/a", "G/1/b", "G/2/a", "G/2/b"):
            self.put(rel, rel[-1] if rel[0] == "G" else "same")
        self.dup("d1", "D/1", "D/2"); self.dup("d4", "G/1", "G/2", files=2)
        self.wait(O.apply(["d1", "d4"], 3, {"dup": "move"}))
        self.assertTrue(self.has("_Duplicates/D/2") and self.has("_Duplicates/G/2/b") and not self.has("D/2") and not self.has("G/2"))
        self.assertEqual(self.wait(O.undo())["status"], "done")
        self.assertTrue(self.has("D/2") and self.has("G/2/a") and self.has("G/2/b"))

    def test_empty_file_that_got_content_stays(self):
        O.PLAN.clear()
        self.put("N/note.md", "text"); self.put("N/none.md", "")
        O.PLAN["suggestions"] = {"j1": {"id": "j1", "kind": "junk", "junk": "empty", "op": "delete", "drive": "g",
                                         "keys": ["g:N/note.md", "g:N/none.md"], "files": 2}}
        j = self.wait(O.apply(["j1"], 2))
        self.assertTrue(self.has("N/note.md")); self.assertFalse(self.has("N/none.md"))
        self.assertEqual(j["result"]["why"], [["g:N/note.md", "changed"]])

    def test_apply_then_undo(self):
        O.PLAN.clear()
        O.PLAN["suggestions"] = {
            "s0": {"id": "s0", "kind": "sort", "op": "move", "drive": "g", "dest": "Images", "keys": ["g:a.jpg", "g:b.jpg", "g:c.jpg"], "files": 3},
            "s1": {"id": "s1", "kind": "junk", "op": "delete", "drive": "g", "keys": ["g:junk.tmp"], "files": 1},
            "s2": {"id": "s2", "kind": "merge", "op": "merge", "drive": "g", "src": "g:W", "dest": "W (1)", "keys": ["g:W"], "files": 1}}
        j = self.wait(O.apply(["s0", "s1", "s2"], 5))
        self.assertEqual(j["status"], "done", j)
        ls = lambda: sorted(os.path.relpath(os.path.join(dp, n), self.root) for dp, _, fs in os.walk(self.root) for n in fs)
        # W/r.txt clashes with "W (1)/r.txt" (different content): it is left in place, not overwritten
        self.assertEqual(ls(), ["Images/a.jpg", "Images/b.jpg", "Images/c.jpg", "W (1)/r.txt", "W (1)/s.txt", "W/r.txt"])
        self.assertEqual(open(os.path.join(self.root, "W (1)/r.txt")).read(), "22")
        j = self.wait(O.undo())
        self.assertEqual(j["status"], "done", j)
        self.assertEqual(ls(), ["W (1)/r.txt", "W (1)/s.txt", "W/r.txt", "a.jpg", "b.jpg", "c.jpg"])


if __name__ == "__main__":
    unittest.main()
