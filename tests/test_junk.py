"""python3 tests/test_junk.py — DP-73: '._' AppleDouble files and unused Office '~$' owner files are removed."""
import os, sys, tempfile, time
os.environ.setdefault("DRIVEPINNER_ROOT", tempfile.mkdtemp(prefix="dp-junk-"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core"))
import cli, common as C, service as S

line = "2026/12/17 14:19:19 INFO  : Work/Proposal/._Plan v1.6.xlsx: vfs cache: queuing for upload in 5s"
assert S.JUNK_LOG.search(line).group(1) == "Work/Proposal/._Plan v1.6.xlsx"
assert S.JUNK_LOG.search("x INFO  : ~$WBS v1.6.xlsx: vfs cache: removed").group(1) == "~$WBS v1.6.xlsx"
assert not S.JUNK_LOG.search("x INFO  : Work/Plan v1.6.xlsx: vfs cache: queuing for upload in 5s")

t = os.path.realpath(tempfile.mkdtemp()); now = time.time()  # lsof reports real paths
def put(n, age):
    p = os.path.join(t, n); open(p, "w").write("x"); os.utime(p, (now - age, now - age)); return p
ad_new, ad_old = put("._new.pdf", 10), put("._old.pdf", 120)
assert S.sweep_junk(ad_new, now) is False and S.sweep_junk(ad_old, now) is True and not os.path.exists(ad_old)
doc = os.path.join(t, "Trendex SoW v1.6.docx")
word, excel, young = put("~$endex SoW v1.6.docx", 3600), put("~$Budget.xlsx", 3600), put("~$Young.xlsx", 30)
assert S.sweep_junk(word, now, {doc}) is False and os.path.exists(word)          # its document is open
assert S.sweep_junk(word, now, None) is False                                    # lsof failed: keep
assert S.sweep_junk(excel, now, {doc}) is True and not os.path.exists(excel)     # not open: removed
assert S.sweep_junk(young, now, set()) is False                                  # Office may still be opening it
assert S.sweep_junk(os.path.join(t, "~$gone.xlsx"), now, set()) is True

C.mount_path = lambda d: t
ex = cli.owner_excludes({}, {doc, os.path.join(t, "A [1]", "x.xlsx"), "/elsewhere/y.docx"})
assert ex == ["--exclude", "/~$*", "--exclude", "/A \\[1\\]/~$*"], ex
print("ok")
