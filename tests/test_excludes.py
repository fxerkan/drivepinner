"""python3 tests/test_excludes.py — online-only exceptions inside offline folders."""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
import common as C

t = tempfile.mkdtemp()
C.PINS, C.PENDING, C.EXCLUDES = (os.path.join(t, n) for n in ("pins", "pending", "excludes"))
P, N = "g:K/P", "g:K/P/Decks/NGDE"
C.write_lines(C.PINS, [P, "g:K/HR"]); C.write_lines(C.PENDING, [P])

C.unpin_key(N)                                        # online-only inside an offline folder
assert C.lines(C.PINS) == [P, "g:K/HR"] and C.lines(C.EXCLUDES) == [N]
assert C.offline("g:K/P/new-folder/x.pdf")            # added later: still offline
assert C.offline("g:K/P/Decks/Other")
assert not C.offline(N) and not C.offline(N + "/a.pptx")
assert not C.offline("g:K/Px/a")                      # prefix is not a parent

C.pin_key(P)                                          # Retry of the existing pin keeps the exception
assert C.lines(C.EXCLUDES) == [N]
C.pin_key(N + "/Day 1")                               # pin inside the exception wins again
assert C.offline(N + "/Day 1/a.pptx") and not C.offline(N + "/b.pptx")
C.unpin_key(N + "/Day 1")                             # back: no extra exception, N already covers it
assert C.lines(C.EXCLUDES) == [N] and not C.offline(N + "/Day 1/a.pptx")

C.pin_key(N)                                          # make it offline again: exception gone, no extra pin
assert C.lines(C.EXCLUDES) == [] and C.offline(N + "/b.pptx") and N not in C.lines(C.PINS)

C.unpin_key(N); C.unpin_key(P)                        # unpin the parent: its exceptions go too
C.pin_key("g:K/X")                                    # a plain new pin is still added
assert "g:K/X" in C.lines(C.PINS); C.unpin_key("g:K/X")
assert C.lines(C.PINS) == ["g:K/HR"] and C.lines(C.EXCLUDES) == [] and C.lines(C.PENDING) == []
print("ok")
