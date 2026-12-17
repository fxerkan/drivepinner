# Real files: rclone NFS (main) + guard, FUSE-T SMB (fallback) — 2026-12-17

The user's own Google Drive files. 8 files already in the cache (2 each of docx, xlsx, pdf and png, from pinned folders)
and 12 never downloaded (1 per type per phase). Edits ran on server-side copies of real files in a scratch folder, so no
original was changed. The test ran against an APFS clone of the real VFS cache (22 GB, 157k objects, clone takes 72 s and
no extra space) in its own rclone process, so the live `~/GoogleDrive` was never touched. A counting CONNECT proxy
measured the bytes downloaded. Scripts: `real.py` (phases + guard), `proxy_count.py`, `report_real.py`.

Main method: `rclone rcd` holds the drive's VFS (http serve on a unix socket, as in `hold_vfs`) and runs
`serve/start type=nfs addr=127.0.0.1:<fixed port> nfs_cache_type=disk`. Kernel mount:
`mount -t nfs -o port=P,mountport=P,vers=3,tcp,locallocks,hard,intr,actimeo=1 127.0.0.1:/ <drive folder>`.
Fallback: `mount/mount mountType=cmount` with FUSE-T SMB (`backend=smb,nobonjour`) in the same folder, using the same VFS.

Guard (test timings: probe every 5 s, 10 s timeout, 2 misses; the service uses 20/30/2):
1. The rclone process answers rc (`core/version`): restart only the NFS front end. If that does not help, the provider is
   down: keep the mount and wait. A new process cannot even start without the provider ("couldn't find root directory ID").
2. The process is silent: `kill -9`, start it again on the same port. The kernel mount stays and its clients wait (hard).
3. NFS cannot start 3 times: unmount and mount FUSE-T SMB in the same folder.

## Results (run3: phases 1-3 + aliases in every phase; run4: guard v2, phases 2-6)

| Phase | Mount identity (st_dev) | Finder aliases + bookmarks | Cached files: opened / avg s / downloaded | Uncached: opened / s | Saves (online / offline) |
|---|---|---|---|---|---|
| 1 NFS start | 436208003 | 8/8 | 8/8 / 1.0 s / 0.06 MB of 15 MB | 4/4 / 1.5-3.4 s | 8/8: 0.8-1.5 s / 0.05-0.09 s |
| 2 NFS front end restart | same | 8/8 | 2/2 / 0.05 s / 0 MB | - | - |
| 3 rclone silent (SIGSTOP), guard | same | 8/8 | 8/8 / 1.1 s / 0.07 MB | 4/4 / 2.5-3.6 s | 8/8: 0.1-4.9 s / 0.1-0.7 s |
| 4 provider stall 68 s, guard v2 | same | 8/8 | 9/10 reads during the stall | stalled read ends with EIO | - |
| 5 NFS impossible: FUSE-T SMB | 905970052 (new) | 8/8 | 8/8 / 1.5 s / 0.12 MB | 4/4 / 1.3-2.6 s, one png 26-29 s | 8/8: 1.1-3.9 s / 0.05-3.0 s |
| 6 back to NFS | 436208005 (new) | 8/8 | 2/2 / 0.06 s / 0 MB | - | - |

- Front end restart: 0.1 s, the mount answered again after 2.2 s, a read started during it finished (rc 0).
- Silent rclone process: detected after 25 s, recovered after 87 s (48 s of it is the cache scan of the new process).
  A read and an Office-style save started while rclone was frozen waited and then completed. The save reached Drive.
- Provider stall with guard v2: no restart, folder listings 8/10 and cached reads 9/10 answered during the stall (the
  earlier FUSE-T SMB bench: 0/12). The mount answered at once when the provider came back.
- Fallback: 75 s from detection (cache scan of the new process included), the folder identity changes, aliases still resolve.
- All 24 saves were verified on Drive (`rclone cat`, marker found).
- Cached files were never downloaded again: 0-0.12 MB (metadata) for 15 MB of files, across restarts and the SMB switch.

## Problems found

- **NFS writes `._name` AppleDouble files to Drive** for every saved file. macOS stores `com.apple.provenance` that way
  when the server has no extended attributes (NFSv3). 16 such files for 16 saves; FUSE-T SMB (`noappledouble`) made none.
  `--exclude "._*"` (serve or process wide) only hides them; they are still uploaded. Needs a cleanup like DP-70.
- Restarting the whole rclone process during a provider outage leaves the mount without a server until the network is
  back (the new process cannot start). Guard v1 did that; guard v2 only kills a process that does not answer rc.
- A process restart rescans the cache (48-52 s for 157k objects); the kernel mount survives it, clients only wait.
- Paralel `rclone copyto` into a new Drive folder created duplicate folders (Drive allows two folders with one name);
  create folders first.
