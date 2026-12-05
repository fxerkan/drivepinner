# Making rclone mounts truly offline on macOS (and getting rid of File Provider freezes)

**Problem:** Google Drive / OneDrive / Dropbox clients on macOS use Apple's File Provider. With large libraries, `fileproviderd` indexes every item for Spotlight, eats CPU and freezes Finder. An rclone mount avoids that, but it has two offline gaps.

**Stack:** rclone (official build, `go/tags: cmount`) · FUSE-T (no kext) · Python stdlib · Swift (menu bar + Finder Sync extension).

## Gap 1: rclone can't mount without network

```
CRITICAL: Failed to create file system for "gdrive:": couldn't find root directory ID
```

Even with gigabytes in `--cache-dir`, nothing is reachable at boot without internet.

## Gap 2: uncached reads hang when the network drops

With `--vfs-cache-mode full`, cached files still open, but the first read of an uncached file retries for ~3 minutes (Drive pacer backoff × 10 VFS retries) inside an NFS call that can't be interrupted. `--contimeout` / `--timeout` / `--low-level-retries` don't shorten it enough.

## Fix: switch to a cache view

rclone stores a record per cached file in `vfsMeta/<remote>/<path>`:

```json
{"Size": 1927, "Rs": [{"Pos": 0, "Size": 1927}], "Dirty": false}
```

A file is complete when its ranges (`Rs`) cover `0..Size` (or it is `Dirty`, i.e. a local edit not yet uploaded). List those:

```python
def complete(meta):
    if meta.get("Dirty"):
        return True
    pos = 0
    for r in sorted(meta.get("Rs") or [], key=lambda r: r["Pos"]):
        if r["Pos"] > pos:
            return False
        pos = max(pos, r["Pos"] + r["Size"])
    return pos >= meta.get("Size", 0)
```

When the provider is unreachable (probe `host:443` every 5 s, two misses), unmount the cloud mount and mount the cache itself:

```sh
rclone mount ~/Library/Caches/.../vfs/gdrive ~/GoogleDrive \
  --read-only --files-from complete-files.txt --volname "Google Drive (offline)"
```

Two good probes → back to the cloud mount via `rc mount/mount`. Dirty files upload on their own after the remount.

## Verify it

`tests/offline_e2e.sh` runs an isolated instance behind a local CONNECT proxy and kills the proxy to simulate the outage: online read → network lost → checksums match in the offline view, uncached files hidden, listing instant → network back → restart with no network. All 11 checks pass.

## Other details worth copying

- Pass the RC password through `RCLONE_RC_USER` / `RCLONE_RC_PASS`, not `--rc-pass` (visible in `ps`).
- A large cache (225k objects) makes `mount/mount` take ~2 minutes: don't put a 60 s timeout on it.
- Homebrew's rclone has no `cmount`; check `rclone version | grep cmount`.
- macOS prints `/private/tmp` for `/tmp` in `mount(8)`: compare real paths.

Full project (add-drive wizard with in-app sign-in, multi-drive web UI, Finder menu, pinning): **github.com/fxerkan/drivepinner** (MIT).
