"""python3 tests/test_partial_reads.py — real bytes in the history (DP-74), on disk / online only in Analyze (DP-76)."""
import os, sys, tempfile
os.environ["DRIVEPINNER_ROOT"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
import common as C, ops, web

GB = 1 << 30
read = lambda got, **k: {"name": "B/big.zip", "size": 15 * GB, "bytes": got, "srcFs": "g:", **k}
row = lambda t: web.history_row(t, 1.0, "g", "down")
assert row(read(1000))["size"] == 1000 and row(read(1000))["full"] == 15 * GB       # unzip -l: only the end was read
assert row(read(15 * GB))["size"] == 15 * GB and "full" not in row(read(15 * GB))
assert web.empty_read(read(0)) and not web.empty_read(read(0, error="x")) and not web.empty_read(read(5))
assert not web.empty_read(read(0, dstFs="g:")) and row(read(0, dstFs="g:"))["size"] == 15 * GB  # server-side move
assert not web.empty_read({"name": "e", "size": 0, "bytes": 0})                      # an empty file is complete
assert "bytes" not in (old := {"name": "a", "size": 7}) and row(old)["size"] == 7
hist = [{"t": 1.0, "drive": "g", "name": "B/big.zip", "size": 9, "dir": "down", "error": ""}, row(read(1000))]  # old + new row
st = web.compute_stats(hist, {}, ["g"])
assert st["totals"]["down"] == 1009 and st["mostDownloaded"][0] == {"drive": "g", "name": "B/big.zip", "count": 2, "bytes": 1009}

d = {"id": "g", "remote": "g:", "name": "G", "mount": "~/G"}
base = C.cache_dir(d); os.makedirs(f"{base}/A/s")
with open(f"{base}/A/full.bin", "wb") as f: f.write(b"x" * 5000)
with open(f"{base}/A/s/tiny", "wb") as f: f.write(b"x" * 10)
with open(f"{base}/A/part.bin", "wb") as f: f.truncate(64 << 20); f.write(b"x" * 4096)  # sparse: 4 KB of 64 MB
with open(f"{base}/A/u\u0308.bin", "wb") as f: f.write(b"x" * 100)                       # decomposed name
assert web.disk_tree("g", "") is None                                                    # not measured yet
web.cache_walk(d)
files = web.DISK["g"]
assert files["A/full.bin"] == 5000 and files["A/s/tiny"] == 10 and 0 < files["A/part.bin"] < 32 << 20
assert files["A/\u00fc.bin"] == 100
t = web.disk_tree("g", "A")
assert web.on_disk(t, "s") == 10 and web.on_disk(t, "s", "tiny") == 10 and web.on_disk(t, "none") == 0
assert web.on_disk(web.disk_tree("g", ""), "A") == sum(files.values()) and web.disk_tree("g", "A/s") == {"tiny": {"bytes": 10, "kids": {}}}

ops.load_index = lambda did: {"files": [["A/full.bin", 5000, 0, ""], ["A/part.bin", 64 << 20, 0, ""], ["A/gone", 99, 0, ""]]}
ops.index_info = lambda did: {"files": 3}
names = lambda w: [f["path"] for f in ops.report("g", where=w, disk=files)["large"]]
assert names("") == ["A/part.bin", "A/full.bin", "A/gone"] and names("disk") == ["A/full.bin"]
assert names("online") == ["A/part.bin", "A/gone"]
print("ok")
