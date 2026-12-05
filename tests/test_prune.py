"""python3 tests/test_prune.py — selection logic of `drivepinner prune`."""
import os, sys, unicodedata
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
import cli

nfd = unicodedata.normalize("NFD", "Çağrı/a.md")
cached = ["Çağrı/a.md", "x/gone.md", "x/dirty.md", "x/kept.md"]
remote = [nfd, "x/kept.md"]  # provider hands back NFD: still a match
assert cli.prune_candidates(cached, remote, {"x/dirty.md"}) == ["x/gone.md"]
assert cli.prune_candidates([], remote, set()) == []
print("ok")
