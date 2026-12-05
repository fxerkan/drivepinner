"""python3 -m unittest tests/test_messages.py — every user-visible message exists in English and Turkish.

- core/common.py MSGS (backend errors, limits, hints): both texts, same {placeholders}, and every key the code
  uses (C.msg / C.UserError / C.NotFound / C.OverLimit / C.Exists) is in the catalogue.
- C.tr(en, tr) calls (notifications) always carry both texts.
- core/web/index.html: the en and tr dictionaries have the same keys and placeholders.
Runs without a DrivePinner instance (uses a throwaway DRIVEPINNER_ROOT).
"""
import ast, glob, os, re, sys, tempfile, unittest

os.environ.setdefault("DRIVEPINNER_ROOT", tempfile.mkdtemp(prefix="dp-msg-"))
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "core"))
import common as C  # noqa: E402

PH = re.compile(r"\{(\w+)\}")
KEYED = {"msg", "UserError", "NotFound", "OverLimit", "Exists"}


def read(p):
    with open(p) as f:
        return f.read()


def calls():
    """(file, line, function name, args) of every C.<fn>(...) call in core/*.py."""
    for f in glob.glob(os.path.join(ROOT, "core", "*.py")):
        for n in ast.walk(ast.parse(read(f), f)):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) \
                    and n.func.value.id == "C":
                yield os.path.basename(f), n.lineno, n.func.attr, n


def ui_dicts():
    s = read(os.path.join(ROOT, "core", "web", "index.html"))
    en = s[s.index("\nen:{"):s.index("\ntr:{")]
    tr = s[s.index("\ntr:{"):s.index("\n}};", s.index("\ntr:{"))]
    pair = re.compile(r'(?:"([^"\\]+)"|\b([A-Za-z_][\w]*))\s*:\s*"((?:[^"\\]|\\.)*)"')
    return [{(m.group(1) or m.group(2)): m.group(3) for m in pair.finditer(b)} for b in (en, tr)]


class Messages(unittest.TestCase):
    def test_catalogue_has_both_languages(self):
        self.assertTrue(C.MSGS)
        for k, v in C.MSGS.items():
            self.assertEqual(len(v), 2, k)
            en, tr = v
            self.assertTrue(en.strip() and tr.strip(), k)
            self.assertEqual(set(PH.findall(en)), set(PH.findall(tr)), f"placeholders differ: {k}")

    def test_every_used_key_exists(self):
        used = 0
        for f, line, fn, n in calls():
            if fn not in KEYED:
                continue
            self.assertTrue(n.args and isinstance(n.args[0], ast.Constant), f"{f}:{line}: key must be a literal")
            key = n.args[0].value
            self.assertIn(key, C.MSGS, f"{f}:{line}: unknown message key {key!r}")
            need = set(PH.findall(C.MSGS[key][0]))
            self.assertEqual(need, {kw.arg for kw in n.keywords}, f"{f}:{line}: params of {key!r}")
            used += 1
        self.assertGreater(used, 40)

    def test_tr_calls_have_both_texts(self):
        for f, line, fn, n in calls():
            if fn == "tr":
                self.assertEqual(len(n.args), 2, f"{f}:{line}")

    def test_msg_follows_language_setting(self):
        real = C.settings
        try:
            C.settings = lambda: real() | {"language": "tr"}
            self.assertEqual(C.msg("deleteCap", files=5, cap=3), "5 dosya, 3 dosyalık güvenlik sınırından fazla (Ayarlar > Güvenlik)")
            e = C.OverLimit("deleteCap", files=5, cap=3)
            self.assertIsInstance(e, PermissionError)
            self.assertEqual((e.key, e.params), ("deleteCap", {"files": 5, "cap": 3}))
            C.settings = lambda: real() | {"language": "en"}
            self.assertEqual(str(C.UserError("notOnline", name="Dropbox")), "Dropbox is not online")
            self.assertIsInstance(C.NotFound("notFound"), LookupError)
        finally:
            C.settings = real

    def test_ui_dictionaries_match(self):
        en, tr = ui_dicts()
        self.assertGreater(len(en), 300)
        self.assertEqual(sorted(set(en) - set(tr)), [], "keys missing in tr")
        self.assertEqual(sorted(set(tr) - set(en)), [], "keys missing in en")
        for k in en:
            self.assertEqual(set(PH.findall(en[k])), set(PH.findall(tr[k])), f"placeholders differ: {k}")


if __name__ == "__main__":
    unittest.main()
