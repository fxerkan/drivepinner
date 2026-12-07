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
        self.assertEqual((d["keep"], d["keys"], d["select"]), ("g:a.jpg", ["g:Pictures/dup/a.jpg"], True))
        self.assertEqual(p["before"]["dupWaste"], 10)
        self.assertIn({"k": "oldLarge", "n": 1, "bytes": 200 << 20}, p["insights"])
        self.assertTrue(all(s["id"] for s in p["suggestions"]))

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

        def rc(cmd, timeout=0, **k):
            if cmd == "operations/mkdir":
                os.makedirs(P(k["fs"], k["remote"]), exist_ok=True)
            elif cmd == "operations/stat":
                p = P(k["fs"], k["remote"])
                return {"item": {"IsDir": os.path.isdir(p)} if os.path.exists(p) else None}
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
            elif cmd == "operations/rmdirs":
                p = P(k["fs"], k["remote"])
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
