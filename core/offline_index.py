#!/usr/bin/env python3
"""List files that are completely present in an rclone VFS cache.

Used for the offline mount: rclone cannot start a cloud mount without network (it must look up the
root folder ID), so DrivePinner mounts the cache directory itself, read-only, filtered to this list.
Sparse/partial files (ranges not covering the whole size) are left out: they would read as zeros.
Dirty files (written locally, upload pending) are complete by definition and are kept.

usage: offline_index.py <cache-dir>/vfsMeta/<remote> [> files-from.txt]
"""
import json, os, sys


def complete(meta):
    size = meta.get("Size", 0)
    if meta.get("Dirty"):
        return True
    pos = 0
    for r in sorted(meta.get("Rs") or [], key=lambda r: r["Pos"]):
        if r["Pos"] > pos:
            return False  # gap
        pos = max(pos, r["Pos"] + r["Size"])
    return pos >= size


def index(meta_root):
    for dirpath, _, files in os.walk(meta_root):
        for name in files:
            p = os.path.join(dirpath, name)
            try:
                with open(p) as f:
                    if complete(json.load(f)):
                        yield os.path.relpath(p, meta_root)
            except (OSError, ValueError):
                pass


def _selfcheck():
    assert complete({"Size": 10, "Rs": [{"Pos": 0, "Size": 10}]})
    assert complete({"Size": 10, "Rs": [{"Pos": 5, "Size": 5}, {"Pos": 0, "Size": 6}]})
    assert not complete({"Size": 10, "Rs": [{"Pos": 0, "Size": 4}, {"Pos": 5, "Size": 5}]})
    assert not complete({"Size": 10, "Rs": None})
    assert complete({"Size": 10, "Rs": None, "Dirty": True})
    assert complete({"Size": 0, "Rs": None})


if __name__ == "__main__":
    if sys.argv[1:] == ["--selfcheck"]:
        _selfcheck(); print("ok"); sys.exit(0)
    for rel in index(sys.argv[1]):
        print(rel)
