"""Organize My Files: a cleanup plan built from the scan indexes (+ optional AI ideas), applied only on approval.

Nothing here touches a drive except apply()/undo(), which run only the suggestions the user ticked and confirmed.
"""
import hashlib, json, os, re, shutil, subprocess, tempfile, threading, time
from collections import Counter, defaultdict

import common as C
import ops

CATS = {  # category -> extensions; folder names a user may already use for it
    "Images": ({"jpg", "jpeg", "png", "gif", "heic", "heif", "webp", "tif", "tiff", "bmp", "svg", "raw", "cr2", "nef", "dng"},
               {"images", "photos", "pictures", "pics", "resimler", "fotoğraflar", "fotograflar", "görseller"}),
    "Videos": ({"mp4", "mov", "m4v", "avi", "mkv", "wmv", "webm", "3gp"}, {"videos", "movies", "videolar", "filmler"}),
    "Audio": ({"mp3", "m4a", "wav", "flac", "aac", "ogg", "aiff"}, {"audio", "music", "müzik", "muzik", "ses"}),
    "PDFs": ({"pdf"}, {"pdfs", "pdf"}),
    "Documents": ({"doc", "docx", "odt", "rtf", "txt", "md", "pages", "gdoc"}, {"documents", "docs", "belgeler", "dokümanlar"}),
    "Spreadsheets": ({"xls", "xlsx", "csv", "ods", "numbers", "gsheet"}, {"spreadsheets", "sheets", "tablolar"}),
    "Presentations": ({"ppt", "pptx", "key", "odp", "gslides"}, {"presentations", "slides", "sunumlar"}),
    "Archives": ({"zip", "rar", "7z", "tar", "gz", "tgz", "bz2", "xz"}, {"archives", "arşiv", "arsiv", "zips"}),
    "Installers": ({"dmg", "pkg", "exe", "msi", "apk", "iso", "deb", "rpm"}, {"installers", "setup", "kurulumlar"}),
}
EXT_CAT = {e: c for c, (es, _) in CATS.items() for e in es}
INBOX = {"downloads", "indirilenler", "desktop", "masaüstü", "masaustu", "unsorted", "inbox"}  # their direct files count as loose
MIN_SORT = 3                      # don't suggest a folder for fewer loose files of one kind
OLD_LARGE = (100 << 20, 2 * 365)  # insight: files ≥100 MB not modified in 2 years
PLAN = {}                         # last plan: {"at", "suggestions": {id: s}, ...}
UNDO_FILE = f"{ops.WEB_CACHE}/organize-undo.json"
COPY_RE = re.compile(r"^(copy of |kopyası |)(.*?)(\s*\(\d{1,2}\)|\s*[-_]?\s*(copy|kopya|kopyası)(\s*\d+)?)?$", re.I)  # not "X 2": versions


def category(name):
    return EXT_CAT.get(name.rsplit(".", 1)[-1].lower(), "") if "." in name else ""


def norm_folder(name):
    """'Photos (1)', 'Copy of photos', 'photos - kopya' -> 'photos' (used to find look-alike sibling folders)."""
    m = COPY_RE.match(name.strip())
    return (m.group(2) if m else name).strip().lower()


def _age_days(mtime, now):
    try:
        return (now - time.mktime(time.strptime(mtime[:19], "%Y-%m-%dT%H:%M:%S"))) / 86400
    except ValueError:
        return 0


def build(drives_files, dupes, junk, now=None, cap=100):
    """Pure planner. drives_files: {did: [[path, size, mtime, hash], ...]}; dupes: ops.duplicates()['groups'];
    junk: {did: [path, ...]}. Returns before-stats, insights and suggestions (nothing is changed). Only system junk is
    ticked at the start: every other choice is the user's."""
    now = now or time.time()
    sugg, ins = [], []
    by_cat, total, nfiles, old = Counter(), 0, 0, [0, 0]
    item = lambda did, f: {"key": C.key_of({"id": did}, f[0]), "size": max(0, f[1]), "mtime": f[2]}
    loose_total = 0
    for did, files in drives_files.items():
        tops = {p.split("/", 1)[0] for p, *_ in files if "/" in p}  # existing top-level folders
        loose = defaultdict(list)
        folders = defaultdict(set)   # parent -> child folder names
        under = defaultdict(dict)    # folder -> {relpath inside: size}
        for path, size, mtime, _h in files:
            size = max(0, size); total += size; nfiles += 1
            name = path.rsplit("/", 1)[-1]
            cat = category(name)
            by_cat[cat or "Other"] += size
            if size >= OLD_LARGE[0] and _age_days(mtime, now) > OLD_LARGE[1]:
                old[0] += 1; old[1] += size
            parts = path.split("/")
            for i in range(1, len(parts)):
                folders["/".join(parts[:i - 1])].add(parts[i - 1])
                under["/".join(parts[:i])]["/".join(parts[i:])] = size
            par = "/".join(parts[:-1])
            if cat and (not par or (len(parts) == 2 and parts[0].lower() in INBOX)):
                loose[cat].append((path, size, mtime))
        for cat, items in sorted(loose.items()):
            loose_total += len(items)
            if len(items) < MIN_SORT:
                continue
            dest = next((t for t in sorted(tops) if t.lower() in CATS[cat][1] or t.lower() == cat.lower()), cat)
            items = [f for f in items if f[0].rsplit("/", 1)[0] != dest]
            if items:
                sugg.append({"kind": "sort", "op": "move", "drive": did, "cat": cat, "dest": dest, "newFolder": dest not in tops,
                             "items": [item(did, f) for f in items], "files": len(items),
                             "bytes": sum(f[1] for f in items), "saves": 0, "select": False})
        for par, kids in folders.items():  # look-alike siblings: merge into the one holding most files
            groups = defaultdict(list)
            for k in kids:
                groups[norm_folder(k)].append(k)
            for g in groups.values():
                if len(g) < 2:
                    continue
                full = lambda k: f"{par}/{k}" if par else k
                g.sort(key=lambda k: (-len(under[full(k)]), len(k)))
                target = full(g[0])
                for k in g[1:]:
                    src = full(k)
                    clash = [r for r, s in under[src].items() if r in under[target] and under[target][r] != s]
                    sugg.append({"kind": "merge", "op": "merge", "drive": did, "src": C.key_of({"id": did}, src),
                                 "dest": target, "keys": [C.key_of({"id": did}, src)], "files": len(under[src]),
                                 "bytes": sum(under[src].values()), "saves": 0, "conflicts": len(clash),
                                 "select": False})
        groups = defaultdict(list)   # (kind, folder) -> junk files; empty files per folder, so each title says where
        wanted = set(junk.get(did) or ())
        for f in files:
            if f[0] in wanted:
                kind = ops.junk_kind(f[0], f[1]) or "system"
                groups[kind, "/".join(f[0].split("/")[:-1][:2]) if kind == "empty" else ""].append(f)
        few = [k for k, fs in groups.items() if k[0] == "empty" and k[1] and len(fs) < 3]
        if len(few) > 1:  # folders with one or two empty files share one suggestion
            groups["empty", None] = [f for k in few for f in groups.pop(k)]
        for (kind, folder), fs in sorted(groups.items(), key=lambda kv: (kv[0][0] != "system", kv[0][0] != "lock", -len(kv[1]))):
            fs.sort(key=lambda f: f[0])
            parts = -(-len(fs) // cap)  # batches of the safety limit, so each one can be applied
            for n in range(parts):
                part = fs[n * cap:(n + 1) * cap]
                sz = sum(max(0, f[1]) for f in part)
                sugg.append({"kind": "junk", "op": "delete", "drive": did, "junk": kind, "folder": folder, "part": n + 1,
                             "parts": parts, "items": [item(did, f) for f in part], "files": len(part), "bytes": sz,
                             "saves": sz, "select": kind == "system"})
    dup_waste = 0
    for g in dupes:
        dup_waste += g["waste"]
        sugg.append(dup_suggestion(g))
    budget = cap  # tick deletes only up to the safety limit
    for s in sugg:
        if s["select"]:
            s["select"] = s["files"] <= budget
            budget -= s["files"] if s["select"] else 0
    for s in sugg:
        s.setdefault("keys", [e["key"] for e in s.get("items", [])])
        # stable: a tick must never move to another suggestion when the plan is built again
        s.setdefault("id", s["kind"][0] + hashlib.sha1("\n".join([s["kind"], s.get("dest", ""), *s["keys"]]).encode()).hexdigest()[:12])
    top = by_cat.most_common(3)
    if top:
        ins.append({"k": "topCats", "cats": [[c, b] for c, b in top]})
    if old[0]:
        ins.append({"k": "oldLarge", "n": old[0], "bytes": old[1]})
    if loose_total:
        ins.append({"k": "loose", "n": loose_total})
    conf = sum(1 for s in sugg if s.get("conflicts"))
    if conf:
        ins.append({"k": "conflicts", "n": conf})
    before = {"bytes": total, "files": nfiles, "dupWaste": dup_waste, "loose": loose_total,
              "junkBytes": sum(s["bytes"] for s in sugg if s["kind"] == "junk"),
              "junkFiles": sum(s["files"] for s in sugg if s["kind"] == "junk"),
              "lookalike": sum(1 for s in sugg if s["kind"] == "merge")}
    return {"before": before, "byCat": dict(by_cat), "insights": ins, "suggestions": sugg}


def dup_suggestion(g):
    """A duplicate group as a suggestion: the first copy stays unless the user picks another one."""
    items = [{k: e.get(k) for k in ("key", "size", "mtime")} | {"files": e.get("files", 1)} for e in
             sorted(g["items"], key=lambda e: (e["path"].count("/"), len(e["path"]), e["mtime"]))]
    return {"id": g.get("id") or ops.group_id(e["key"] for e in items), "kind": "dup", "op": "delete",
            "drive": g["items"][0]["drive"], "keep": items[0]["key"], "keys": [e["key"] for e in items[1:]], "items": items,
            "match": g["match"], "hashType": g.get("hashType", ""), "isDir": bool(g.get("isDir")), "size": g["size"],
            "hash": g["items"][0].get("hash", ""), "files": sum(e["files"] for e in items[1:]), "bytes": g["waste"], "saves": g["waste"], "select": False}


def files_of(what, limit=200):
    """Biggest files behind an insight: "old" (big and not changed for years) or a category name ("Videos", "Other")."""
    now, out = time.time(), []
    for d in C.drives(False):
        for path, size, mtime, _ in (ops.load_index(d["id"]) or {"files": []})["files"]:
            if (size >= OLD_LARGE[0] and _age_days(mtime, now) > OLD_LARGE[1]) if what == "old" else \
                    (size > 0 and (category(path.rsplit("/", 1)[-1]) or "Other") == what):
                out.append({"key": C.key_of(d, path), "size": size, "mtime": mtime})
    out.sort(key=lambda e: -e["size"])
    return {"what": what, "total": len(out), "bytes": sum(e["size"] for e in out), "items": out[:limit]}


def plan():
    files, junk, scanned = {}, {}, {}
    for d in C.drives(False):
        idx = ops.load_index(d["id"])
        if not idx:
            continue
        files[d["id"]] = idx["files"]
        scanned[d["id"]] = ops.index_info(d["id"])
        junk[d["id"]] = [j["path"] for j in ops.report(d["id"], limit=0)["junk"]]
    dup = ops.duplicates(limit=100000)
    p = build(files, dup["groups"], junk, cap=int(C.settings()["maxDelete"]))
    p["tops"] = dup["tops"]
    ai = [s for s in PLAN.get("suggestions", {}).values() if s["kind"] == "ai"]
    p["suggestions"] += ai
    p.update(at=int(time.time()), scanned=scanned, ai=ai_status(), undo=bool(C.read_json(UNDO_FILE, None)))
    PLAN.clear()
    PLAN.update(p | {"suggestions": {s["id"]: s for s in p["suggestions"]}})
    return p


# ---------------------------------------------------------------- optional AI ideas (local Claude Code CLI, opt-in)
def _claude():
    if C.CONTAINER:
        return ""
    return shutil.which("claude") or next((p for p in ("/opt/homebrew/bin/claude", "/usr/local/bin/claude",
                                                         os.path.expanduser("~/.local/bin/claude")) if os.path.exists(p)), "")


def ai_status():
    return {"available": bool(_claude()), "enabled": C.settings().get("organizeAi") == "claude"}


def ai_summary(did, files, limit=300):
    """What is sent to the AI: folder names with counts/sizes and up to `limit` loose file names. No contents."""
    tops = Counter(); sizes = Counter(); loose = []
    for path, size, *_ in files:
        parts = path.split("/")
        key = "/".join(parts[:2]) if len(parts) > 2 else (parts[0] if len(parts) > 1 else "")
        if key:
            tops[key] += 1; sizes[key] += max(0, size)
        elif len(loose) < limit:
            loose.append(path)
    return {"drive": did, "folders": [[k, n, sizes[k]] for k, n in tops.most_common(200)], "looseFiles": loose}


PROMPT = """You organize a cloud drive. Below is its folder list (path, file count, bytes) and the loose files in its root.
Suggest at most 40 moves that make the structure clearer: put loose files into an existing folder that fits, or into a
short new folder name. Never suggest deleting. Reply with JSON only:
{"moves":[{"from":"<exact loose file or folder path>","to":"<destination folder path>","why":"<max 12 words>"}]}

"""


def ai_suggest(did):
    """Background job: ask the local Claude CLI for move ideas; keep only ones whose source exists in the index."""
    if not ai_status()["enabled"]:
        raise C.UserError("orgAiOff")
    exe, idx = _claude(), ops.load_index(did)
    if not exe:
        raise C.UserError("orgAiMissing")
    if not idx:
        raise C.UserError("orgScanFirst")
    summary = ai_summary(did, idx["files"])
    j = ops.new_job("organize-ai", C.drive(did)["name"], drive=did)

    def run():
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out = subprocess.run([exe, "-p", "--tools", "", "--strict-mcp-config", "--output-format", "text"],
                                     input=PROMPT + json.dumps(summary, ensure_ascii=False), capture_output=True,
                                     text=True, timeout=300, cwd=tmp).stdout
            raw = json.loads(out[out.index("{"):out.rindex("}") + 1])
            paths = {p for p, *_ in idx["files"]}
            dirs = {"/".join(p.split("/")[:i]) for p in paths for i in range(1, p.count("/") + 1)}
            got = []
            for m in (raw.get("moves") or [])[:40]:
                src, dst = C.clean_rel(str(m.get("from", ""))), C.clean_rel(str(m.get("to", "")))
                if not src or not dst or src == dst or dst.startswith(src + "/") or (src not in paths and src not in dirs):
                    continue
                if ops.parent(src) == dst:
                    continue
                files_in = [p for p in paths if p == src or p.startswith(src + "/")]
                got.append({"kind": "ai", "op": "move", "drive": did, "dest": dst, "newFolder": dst not in dirs,
                            "keys": [C.key_of({"id": did}, src)], "files": len(files_in),
                            "bytes": sum(max(0, s) for p, s, *_ in idx["files"] if p in set(files_in)),
                            "saves": 0, "why": str(m.get("why", ""))[:120], "select": False})
            keep = [s for s in PLAN.get("suggestions", {}).values() if s["kind"] != "ai" or s["drive"] != did]
            PLAN["suggestions"] = {s["id"]: s for s in keep}
            for s in got:
                s["id"] = "a" + hashlib.sha1("\n".join([s["dest"], *s["keys"]]).encode()).hexdigest()[:12]
                PLAN["suggestions"][s["id"]] = s
            j["result"] = {"suggestions": len(got)}
            ops.finish(j)
        except Exception as e:
            ops.finish(j, "error", C.msg("orgAiFailed", e=str(e)[:200]))
    threading.Thread(target=run, daemon=True).start()
    return ops.public(j)


# ---------------------------------------------------------------- apply / undo (only what the user approved)
def _mkdir(d, rel):
    if rel:
        C.rc("operations/mkdir", timeout=60, fs=d["remote"], remote=rel)


def _exists(d, rel):
    try:
        return bool(C.rc("operations/stat", timeout=60, fs=d["remote"], remote=rel).get("item"))
    except Exception:
        return False


def _rmdirs(d, rel):
    """Remove a folder that is empty after a move. Some backends removed it already: that is not a failed move."""
    try:
        C.rc("operations/rmdirs", timeout=60, fs=d["remote"], remote=rel, leaveRoot=False)
    except Exception:
        pass


def _move(d, src, dst):
    """Move a file or a folder inside one drive (server side)."""
    it = C.rc("operations/stat", timeout=60, fs=d["remote"], remote=src).get("item")
    if it and it.get("IsDir"):
        C.rc("sync/move", timeout=3600, srcFs=C.fs_of(d, src), dstFs=C.fs_of(d, dst), createEmptySrcDirs=True, deleteEmptySrcDirs=True)
        _rmdirs(d, src)
    else:
        _mkdir(d, ops.parent(dst))
        C.rc("operations/movefile", timeout=600, srcFs=d["remote"], srcRemote=src, dstFs=d["remote"], dstRemote=dst)


def find(i):
    """A suggestion of the current plan, or a duplicate group shown on the Analyze page."""
    s = PLAN.get("suggestions", {}).get(i)
    if s is None:
        s = next((dup_suggestion(g) for g in ops.all_duplicates() if g["id"] == i), None)
    return s


def chosen_form(s, choice):
    """The suggestion with the user's choices: which copy stays, files left out, another destination. The browser only
    picks among the keys of the plan; it cannot add any."""
    s, skip = dict(s), set(choice.get("skip") or ())
    if s["kind"] == "dup":
        keep = (choice.get("keep") or {}).get(s["id"], s["keep"])
        gone = [e for e in s["items"] if e["key"] != keep]
        if len(gone) != len(s["items"]) - 1:
            raise C.UserError("orgNoPlan")
        s.update(keep=keep, keys=[e["key"] for e in gone], files=sum(e["files"] for e in gone))
        if choice.get("dup") == "move":
            s["op"] = "setaside"
    elif s["kind"] in ("junk", "sort"):
        s["keys"] = [k for k in s["keys"] if k not in skip]
        s["files"] = len(s["keys"]) if skip else s["files"]
    if s["kind"] in ("sort", "ai") and s["id"] in (choice.get("dest") or {}):
        dest = C.clean_rel(str(choice["dest"][s["id"]]))
        if not dest:
            raise C.UserError("orgNoPlan")
        s["dest"] = dest
    return s


def blocked(s, key, gone):
    """Why this file must stay ('' = go ahead). Asked at the provider right before the change: the scan may be days old."""
    d, rel = C.split_key(key)
    if s["kind"] == "dup":
        kd, krel = C.split_key(s["keep"])
        if any(s["keep"] == g or s["keep"].startswith(g + "/") for g in gone):
            return "keepGone"
        if ops.unsaved(d, rel) or ops.unsaved(kd, krel):
            return "unsaved"
        return "" if ops.same_content((kd, krel), (d, rel), s.get("isDir")) else "changed"
    it = C.rc("operations/stat", timeout=60, fs=d["remote"], remote=rel).get("item")
    if not it:
        return "missing"
    if s.get("junk") == "empty" and (it.get("Size") != 0 or ops.unsaved(d, rel)):
        return "changed"
    if s.get("junk") == "lock" and _age_days(it.get("ModTime", ""), time.time()) < 1:
        return "inUse"  # the document may be open right now
    return ""


def apply(ids, confirm, choice=None):
    """Run the approved suggestions as one background job. `confirm` must equal the number of files they touch.
    choice: {"keep": {id: key}, "skip": [key], "dest": {id: folder}, "dup": "delete" | "move"}."""
    chosen = [find(i) for i in ids]
    if not chosen or None in chosen:
        raise C.UserError("orgNoPlan")
    chosen = [chosen_form(s, choice or {}) for s in chosen]
    touched = sum(s["files"] for s in chosen)
    if int(confirm or -1) != touched:
        raise C.UserError("selectionChanged")
    dels = sum(s["files"] for s in chosen if s["op"] == "delete")
    cap = int(C.settings()["maxDelete"])
    if dels > cap:
        raise C.OverLimit("deleteCap", files=dels, cap=cap)
    used = {s["drive"] for s in chosen} | {k.split(":", 1)[0] for s in chosen for k in [*s["keys"], *([s["keep"]] if s.get("keep") else [])]}
    ops.need_online(*[C.drive(i) for i in sorted(used)])
    j = ops.new_job("organize", f"{len(chosen)}", files=touched)

    def run():
        undo, done, skipped, errs, gone, refresh = [], 0, [], [], [], defaultdict(set)
        for s in chosen:
            if j.get("_cancel"):
                break
            d = C.drive(s["drive"])
            try:
                if s["op"] in ("delete", "setaside"):
                    for k in s["keys"]:
                        if j.get("_cancel"):
                            break
                        kd, rel = C.split_key(k)  # copies of one group can be on different drives
                        n = next((e.get("files", 1) for e in s.get("items", []) if e["key"] == k), 1)
                        try:
                            why = blocked(s, k, gone)
                            to = ops.join(ops.DUP_DIR, rel)
                            if not why and s["op"] == "setaside" and _exists(kd, to):
                                why = "exists"
                            if why:
                                skipped.append([k, why]); continue
                            if s["op"] == "setaside":
                                undo.append([kd["id"], to, rel]); refresh[kd["id"]].add("")
                                _move(kd, rel, to)
                            elif s.get("isDir"):
                                C.rc("operations/purge", timeout=600, fs=kd["remote"], remote=rel)
                            else:
                                C.rc("operations/deletefile", timeout=120, fs=kd["remote"], remote=rel)
                        except Exception as e:  # one file must not stop the others
                            errs.append(f"{rel.rsplit('/', 1)[-1]}: {str(e)[:150]}"); continue
                        gone.append(k); refresh[kd["id"]].add(ops.parent(rel)); done += n
                        j["progress"] = {"done": done, "files": touched, "skipped": len(skipped)}
                elif s["op"] == "move":
                    _mkdir(d, s["dest"])
                    for k in s["keys"]:
                        _, rel = C.split_key(k)
                        to = ops.join(s["dest"], rel.rsplit("/", 1)[-1])
                        if _exists(d, to):
                            skipped.append([k, "exists"]); continue
                        undo.append([d["id"], to, rel])
                        _move(d, rel, to)
                        gone.append(k)
                        refresh[d["id"]].update({ops.parent(rel), s["dest"]}); done += 1
                        j["progress"] = {"done": done, "files": touched, "skipped": len(skipped)}
                elif s["op"] == "merge":
                    _, src = C.split_key(s["src"])
                    idx = ops.load_index(d["id"]) or {"files": []}
                    have = {p for p, *_ in idx["files"] if p.startswith(s["dest"] + "/")}
                    inner = [p[len(src) + 1:] for p, *_ in idx["files"] if p.startswith(src + "/")]
                    inner = [r for r in inner if ops.join(s["dest"], r) not in have]  # existing names are left in place
                    undo += [[d["id"], ops.join(s["dest"], r), ops.join(src, r)] for r in inner]  # first: a move can stop halfway
                    C.rc("sync/move", timeout=3600, srcFs=C.fs_of(d, src), dstFs=C.fs_of(d, s["dest"]),
                         createEmptySrcDirs=True, deleteEmptySrcDirs=True, _config={"IgnoreExisting": True})
                    _rmdirs(d, src)
                    gone.append(s["src"]); refresh[d["id"]].update({ops.parent(src), s["dest"]}); done += s["files"]
            except Exception as e:
                errs.append(f"{s['kind']}: {str(e)[:150]}")
            j["progress"] = {"done": done, "files": touched, "skipped": len(skipped), "errors": len(errs)}
        if undo:
            C.write_json(UNDO_FILE, {"at": int(time.time()), "moves": undo})
        for did, rels in refresh.items():
            ops._vfs_refresh(C.drive(did), sorted(rels))
        ops._forget_deleted(gone)
        for s in chosen:
            PLAN.get("suggestions", {}).pop(s["id"], None)
        j["result"] = {"done": done, "skipped": len(skipped), "why": skipped[:50], "errors": errs[:10], "undo": len(undo)}
        ops.on_changed([C.key_of({"id": did}, r) for did, rels in refresh.items() for r in rels])
        ops.finish(j, "canceled" if j.get("_cancel") else "done", "; ".join(errs[:2]) if errs and not done else "")
    threading.Thread(target=run, daemon=True).start()
    return ops.public(j)


def undo():
    """Move back every file the last apply moved (deletes went to the provider's trash and are not undone here)."""
    rec = C.read_json(UNDO_FILE, None)
    if not rec or not rec.get("moves"):
        raise C.NotFound("orgNoUndo")
    j = ops.new_job("organize-undo", f"{len(rec['moves'])}", files=len(rec["moves"]))

    def run():
        done, errs, refresh = 0, [], defaultdict(set)
        for did, now_at, back_to in rec["moves"]:
            d = C.drive(did)
            try:
                _move(d, now_at, back_to)
                refresh[did].update({ops.parent(now_at), ops.parent(back_to)}); done += 1
            except Exception as e:
                errs.append(f"{now_at}: {str(e)[:120]}")
            j["progress"] = {"done": done, "files": len(rec["moves"])}
        for did, rels in refresh.items():
            ops._vfs_refresh(C.drive(did), sorted(rels))
        os.remove(UNDO_FILE)
        j["result"] = {"done": done, "errors": errs[:10]}
        ops.finish(j, "done", "; ".join(errs[:2]) if errs and not done else "")
    threading.Thread(target=run, daemon=True).start()
    return ops.public(j)
