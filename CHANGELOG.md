# Changelog

All notable changes to DrivePinner. Versions follow the `VERSION` file; Docker images are tagged the same
(`fxerkan/drivepinner:<version>`). Documentation: https://drivepinner.fxerkan.com/

## 0.9.13 — 2026-12-30

### Added
- **Start, stop and restart the service** from the menu bar icon (*Stop service* / *Start service*) and the CLI
  (`drivepinner start | stop | restart`); `drivepinner status` without a path shows the service and the drives. A stopped
  service stays stopped: the watchdog and the self-check no longer bring it back or report it as broken.

- **Docker: DrivePinner can open inside a NAS desktop window** (FygoOS and similar). `DRIVEPINNER_FRAME=same-host` lets
  pages of the same host name, on any port, show it in a frame. Off by default; other sites still cannot frame it.
  Docker image only: nothing changes on the Mac.

### Fixed
- **No more false "sign in again" alarms after the Mac wakes up.** Google (and OneDrive) briefly reject an expired access
  key right after sleep; DrivePinner now lists this under *DrivePinner is working on it*, because the key renews by itself
  and the sign-in stays valid. Only a sign-in that is really expired or revoked asks you to add the drive again.
- **Reinstalling or updating no longer stops halfway** when the web page's watchdog restarts the service while the
  installer is replacing it. Before, the web page and the menu bar icon could stay off until the next login.

## 0.9.12 — 2026-12-17

### Added
- **Analyze: filter All / On disk / Online only** in Space (both charts and the list, one drive or all) and Large files.
  It is measured from the files really on this computer, not from the offline marks. (DP-76)

- **Duplicates can be cleaned up where they are found.** Choose the copy that stays by rule (shortest path, deepest
  folder, newest, oldest, offline, a trusted folder) or by clicking it, compare copies side by side with thumbnails and a
  preview, then delete the others or set them aside in `_Duplicates`. Identical folders are found too. (DP-78)
- **Organize: insight cards with buttons, and an "i" on every suggestion** that says what happens, what you gain, what to
  watch for and how to undo it. Click a file type to list its biggest files. The destination of *Sort loose files* can be
  changed, and single files can be left out. (DP-79)
- **Explorer: Online-only for files that are not offline but still have a copy on this Mac** ("Partly downloaded", "On
  this Mac"), on one item or on everything selected. It deletes the cached copy only; offline files, open files and
  edits waiting for upload are kept. The status shows how much is on disk, and the *On this Mac* filter says where the
  copies are. (DP-77)

### Changed
- **Organize ticks only system leftovers at the start**; junk is listed by type and folder instead of "Remove 100
  junk/empty files" several times. `__init__.py`, `.gitkeep` and similar empty files are no longer junk. (DP-79)
- **Online-only exceptions are shown as a folder tree per drive**, like the offline items above them. (DP-75)

### Fixed
- **A frozen drive no longer hangs the Mac for hours.** FUSE-T's server could stay alive but stop answering, and every app
  touching the drive hung with it. DrivePinner now probes each mount, and restarts the server of one that stops
  answering while the provider is reachable. You get a notification.
- **Offline files are no longer removed from the cache after a week without use** and downloaded again the next night.
  *Keep unused files* now applies only to files that are not offline, once a day. (DP-72)
- **Office files open for editing on the NFS fallback too** (local file locks). (DP-71)
- **Leftover `._name` and Office `~$name` files are cleaned up** shortly after they are written, never while the document
  is open. (DP-73)
- **Organize compares copies again right before deleting one.** It trusted the last scan, so a copy could be deleted
  although the other one had changed or was gone. Empty files are checked again too. (DP-78)
- **Ticks in Organize no longer move to other suggestions after the plan is refreshed.** (DP-79)
- **Undo works after merging or moving folders.** On some providers the cleanup of the empty folder failed, and the moves
  were not recorded. (DP-78)
- **Reading a small part of a file no longer counts as downloading all of it.** Listing a 15.6 GB zip with `unzip -l`
  reads a few MB, but Statistics and Activity showed 15.6 GB each time. The bytes really transferred are recorded
  now, with "part of 15.6 GB" next to them, and opens that read nothing are left out. Older history rows keep the
  size they were recorded with. (DP-74)
- **Word, Excel and PowerPoint open files on the mount for editing again.** They showed "Read Only — click
  Duplicate" for every file because FUSE-T's SMB server passed each `flock()` to rclone, which has no lock support,
  and the error came back to Office. DrivePinner now loads FUSE-T through a small bundled library
  (`libdpfuse.dylib`, built from `app/fuselock.c`) that answers locks locally; the SMB server still keeps its own
  lock table. (DP-68)
- **Restarts no longer drop Google Drive to the NFS fallback.** FUSE-T advertised each SMB server over Bonjour, and a
  server that stopped without a goodbye left its name behind; the next mount found that stale name, timed out after
  30 s and DrivePinner fell back to NFS, with the late SMB mount stuck underneath. Mounts now connect straight to
  `127.0.0.1:<port>` with no Bonjour name (Finder lists them under the local server instead of "DrivePinner"), and a
  failed SMB attempt is cleaned up before the fallback, so a folder never holds two mounts. (DP-69)
- **No more `<file>.docx.sb-…` folders left next to Office documents.** Word and Excel save through a temporary
  `.sb-` folder and delete it afterwards; on the SMB mount macOS keeps a file that is deleted while still open as
  `.smbdelete…`, so that delete failed and the folder stayed. The service now removes such a folder a minute later
  once only Office temp files are left in it; a folder holding anything else is never touched. (DP-70)
- **A service restart no longer leaves the drives unmounted for minutes.** FUSE-T's SMB server outlived the old
  rclone, and the new service's `umount -f` of that mount hung in the kernel; the leftover servers are now killed
  before the stale mounts are cleaned up.

## 0.9.11 — 2026-12-15

### Added
- **Online-only exceptions are listed on the Offline page**, each with the offline folder it is inside and a
  *Make offline* button.
- **Bulk changes on the Offline page.** Tick offline items and exceptions (or *Select all*), then *Make offline (N)*
  or *Make online-only (N)* in one go.

### Changed
- Making an exception offline again just removes the exception; it no longer adds a separate offline item under the
  folder.

### Fixed
- Making a single **file** online-only kept its cached copy (folders were cleaned, files were not).

## 0.9.10 — 2026-12-15

### Added
- **Online-only exceptions inside an offline folder.** *Make online-only* on a folder or file inside an offline folder
  now keeps only that item online-only; the rest of the folder, including files and folders added later, stays
  offline. It used to do nothing: the item stayed offline because of its parent. Finder badges, the Explorer, the
  daily refresh and the missing-file counts all respect the exception; making the item offline again removes it.

### Fixed
- **Making something online-only frees the disk right away.** Its cached copies used to stay until they aged out of
  the cache (7 days by default). Files with edits waiting for upload are kept.

## 0.9.9 — 2026-12-14

### Changed
- **The menu bar icon turns red only when something needs you.** Issues now have a level: *critical* (sign in again,
  storage full, an edit that has not reached the cloud for an hour) alerts; everything else is retried by DrivePinner
  and listed under *DrivePinner is working on it*. Settings › *Alert me about* can include every error. Issues you
  ignored no longer colour the icon, and one slow status answer no longer shows as an outage.
- **Issues resolve themselves.** An error moves to *Resolved automatically* once its file was uploaded or downloaded, or
  when it has not come back for a day. OneDrive's locked Personal Vault is explained instead of reported daily.
- **All missing offline files are downloaded automatically.** It used to be 20 files per pass (every 6 hours for big
  folders), and a file that failed once was skipped. Failures are now retried after 5, 10, 20… minutes; a file is
  flagged only after three failures.
- **Missing files are shown in pages**, in a table that fits the window and phones.

### Fixed
- Files edited while a big folder was being checked were listed as "older version in cache" for hours.
- Same-named files in one Google Drive folder, and leftover temporary files of rsync, sed and Python, counted as missing.
- Cached copies of files deleted in OneDrive were never cleaned up when the account has a locked Personal Vault.

## 0.9.8 — 2026-12-11

### Fixed
- **Saving a new file on a drive no longer fails with "Is a directory" or an input/output error.** On FUSE-T's SMB
  backend (the new default, below), a file created while no other file was open on the drive got the details of the
  drive's root folder back, so the save failed (`echo > file`, TextEdit, Word, cp). DrivePinner now keeps one small
  hidden file (`.drivepinner` at the drive root) open while the drive is mounted, which avoids the FUSE-T bug.
- **Old FUSE-T servers are cleaned up.** FUSE-T's SMB servers kept running after an unmount, each holding a port and a
  network name. A remount now stops the ones left for that mount point.
- **The offline list no longer shows files that can never be downloaded as missing.** Google Drive allows two
  folders with the same name in one place; the mount shows only one, so the other's files cannot be reached. They
  were counted as missing on every scan. They are now listed apart, with a note to merge the folders in Drive.
- **The daily check no longer shows a complete offline folder as downloading.** A pinned folder is shown as
  downloading only when files are actually being downloaded.
- **Files no longer hang when opened from a drive.** With FUSE-T's NFS backend, opening some files (a video in
  QuickTime, a file double-clicked in Finder) could hang the app inside macOS, and after that every file in the same
  folder; Finder then reported "There was a problem connecting to the server". FUSE-T's SMB backend opens the same
  files at once, so it is now the default and existing installs move to it once. Mount points, Finder names and
  aliases stay the same; NFS remains selectable in Settings.
- **A remount takes seconds, not a minute.** Each remount used to rescan the whole local cache (190k files: about a
  minute in which the drive could not be opened). DrivePinner now keeps the drive's cache open between remounts
  through a local-only connection (a private socket, not a network port).
- **A drive whose mount died is remounted within seconds.** When FUSE-T's session for a drive ended on its own, a dead
  entry stayed in the Mac's mount table, so DrivePinner kept showing the drive online. Apps could no longer save to
  it (TextEdit: "volume does not support permanent version storage", then save errors) until a manual remount. The
  service now also asks rclone whether it still serves the mount, and clears the dead entry and remounts if not.

## 0.9.7 — 2026-12-10

### Fixed
- **The drive folder no longer disappears when the Mac sleeps or the network drops.** A probe that failed twice (for
  example during a DarkWake with Wi-Fi off) swapped the cloud mount for the read-only offline view and back again
  later. Each swap gave the folder a new identity, so apps lost the folders they had saved (Xnip's screenshot
  location turned "unspecified") and could not write there. A mounted drive now stays mounted: downloaded files
  open, new edits upload after reconnect. The read-only offline view is only used when DrivePinner starts with no
  network.
- **A file the provider stops sending no longer freezes its folder for up to an hour.** rclone now gives up on a
  silent connection after 30 s (was 2 min) with 2 low-level retries (was 3). FUSE-T holds the whole folder while a
  read waits, so before this, Finder, QuickTime and other apps could hang on every file in that folder.

### Added
- **Mount watchdog.** The service checks every 30 s for mount reads stuck on a download and notifies you once
  ("Cloud is slow to answer") when one has waited 2 min. It never remounts, because a remount breaks apps' saved
  folders.

## 0.9.6 — 2026-12-09

### Fixed
- **Two self-healing rclone messages no longer show under "Needs attention" or as Mac notifications.** "vfs cache:
  cached file … is unexpectedly larger than the remote object (0)" appears when the cloud still holds an empty
  placeholder of a file being written on the Mac (e.g. a recording in progress); the local copy is kept and uploaded.
  "failed to read input JSON … socket is not connected" is a status check that hung up before rclone answered. Both
  are listed under "Resolved automatically" with an explanation.

## 0.9.5 — 2026-12-08

### Fixed
- **Finder no longer lists FUSE-T drives under "localhost".** 0.9.4 named the Locations entry "DrivePinner", but
  FUSE-T can only use a name that resolves, so without a hosts entry Finder showed "localhost". DrivePinner now uses
  the name only when `/etc/hosts` has it, otherwise FUSE-T's own "fuse-t". To see "DrivePinner" in Locations:
  `sudo sh -c 'echo "127.0.0.1 DrivePinner" >> /etc/hosts'`, then restart DrivePinner.

## 0.9.4 — 2026-12-08

### Fixed
- **The daily offline refresh no longer re-reads files that are already on the Mac.** It used to read every pinned
  file through the mount each day, even when the cached copy was complete: tens of GB a day through FUSE-T's NFS
  server (`go-nfsv4`) and rclone, for hours, at around 100% CPU. It now reads only files that are missing,
  partly downloaded or changed on the provider.
- **No stuck "Preparing offline" card.** A stopped offline download (`SIGTERM`) now clears its progress entry.
- **Files written while a drive is down are no longer lost or blocking.** An app that saved into the empty drive
  folder while the mount was down (restart, network switch) made the next mount fail ("is not empty") and left
  the files hidden. DrivePinner now moves them aside before mounting and copies them into the drive once it is up,
  never overwriting: a different file with the same name is kept as `name (recovered <time>)`. If a copy cannot
  be verified, the files stay in `~/.config/drivepinner/stray/` and a notification says so.

### Changed
- **Attribute cache defaults to 30 seconds** (was 1). Finder, Spotlight and indexers asking for size/date no longer
  cost a round trip to rclone each second; provider changes still arrive through the 30-second poll.

## 0.9.3 — 2026-12-07

### Added
- **Organize My Files.** A new page builds a cleanup plan from the scan index: remove duplicate copies and junk,
  sort loose files from drive roots and Downloads into folders by kind (reusing folders like *Photos*), and merge
  look-alike folders (`Work` / `Work (1)`, `Copy of …`) without overwriting anything. Before/after figures (space,
  files, duplicate waste, loose files, junk) follow your selection, and **Insights** point out the biggest kinds and
  very old large files. Nothing changes until you tick suggestions, review and confirm; moves can be undone, deletes
  respect the safety limit and use the provider's trash.
- **DrivePinner's own Google sign-in app.** New Google drives use DrivePinner's Google OAuth client when one is
  configured (`drivepinner set-google-client`, or `DRIVEPINNER_GOOGLE_CLIENT_ID` / `_SECRET` in Docker), so they no
  longer share rclone's rate-limited client.
- **Optional AI suggestions (Mac).** With the local Claude Code CLI, the AI assistant suggests where loose files
  belong. Off by default; it sees only folder names, counts and loose file names, never contents, and never deletes.

## 0.9.2 — 2026-12-05

Add-drive wizard and Google Drive reliability, from the first real-world Docker test.

### Fixed
- **No more rclone questions in the normal Google Drive sign-in.** rclone 1.76 asks whether to keep using its
  shared Google client ID (default "No", which then asked for `client_id` / `client_secret`). The wizard now
  answers the questions it can decide itself: shared client ID, Shared Drive (only when you tick "This is a
  Shared Drive"), token replacement, advanced options. Dropbox, Box, pCloud, WebDAV, S3 and SFTP ask nothing;
  OneDrive work accounts still choose what to connect (own OneDrive or a SharePoint site).
- **Provider rate limits are not errors anymore.** Google's `403 rateLimitExceeded` / `userRateLimitExceeded`,
  quota-per-minute and HTTP 429 answers are treated as temporary: the drive stays "Connecting" and the service
  retries the cloud mount after 15 s, 30 s, 60 s … at most every 5 minutes, instead of switching to the offline
  view or showing an error. The wizard's last step waits up to 3 minutes and shows the countdown.
- **Readable error messages everywhere.** Overview banner, drive cards, Drives page, health details, Issues and
  the wizard show one plain sentence (TR/EN) — rate limit, storage full, sign-in expired, access refused, no
  connection — with the raw provider text under "Technical details". Multi-line provider errors are logged on
  one line.

### Added
- **Your own Google client ID** (recommended): an optional, guided step in the wizard (create project → enable
  Drive API → consent screen → OAuth client "Desktop app" → paste ID and secret), so the drive does not depend
  on rclone's shared, rate-limited client ID that rclone retires during 2026. Existing Google drives get a
  "Use my own client ID" action on the Drives page (and in the rate-limit hint): it signs in again with your
  client and reconnects the drive; files and offline copies stay.
- **Back and Next on every wizard step**, with Cancel separate. Back on a question re-asks the previous
  question with your earlier answer selected; before the first question it returns to the sign-in / form step.
- "Learn more" links open the HTML documentation on GitHub Pages in the UI language.

## 0.9.1 — 2026-12-05

First public release. Docker / Linux edition and fixes from its first test on a Raspberry Pi with CasaOS.

### Added
- **Docker / Linux edition** (`fxerkan/drivepinner`, linux/arm64 + linux/amd64, rclone 1.76.0 pinned by SHA256):
  container supervisor (service, web UI, queue, daily job, sync jobs, clean unmount on stop), kernel FUSE mounts
  shared with the host (`rshared`), compose file with CasaOS metadata.
- **Web UI account**: username + password (PBKDF2-HMAC-SHA256), server-side 30-day sessions, rate-limited
  logins, change password; the first visit creates the account or `DRIVEPINNER_USER` / `DRIVEPINNER_PASSWORD`
  preseed it; the access token stays as recovery/API method; `drivepinner reset-account`.
- **Headless provider sign-in**: when the browser is on another device, the wizard shows what the expected
  "can't be reached" page looks like, per-device copy help and a Paste-address button, and forwards the address
  to rclone in the container.

### Changed
- Accessible switches (role=switch, focus ring), stacked on phones.
- Removing a drive purges its history, ignored files, scan/size/listing/quota caches and index.

## 0.9.0 — 2026-12-04

### Added
- **Add-drive wizard** with in-app sign-in for Google Drive, OneDrive, Dropbox, Box and pCloud, forms for iCloud
  Drive, S3, WebDAV and SFTP, any other rclone backend, and existing rclone remotes; account chooser and e-mail
  hint for Google / Microsoft; friendly OneDrive drive names (unusable drives hidden, own drive preselected);
  error explanations with recovery (Back, Retry, switch account).
- Per-file actions for missing offline files, provider badges drawn natively, TR/EN server messages.
- **Sync jobs** (copy, mirror, two-way) with dry-run preview and schedules; **WebDAV shares** for phones on the
  LAN; encrypted folders; analyze (space, large files and junk, duplicates, search, compare).
- Daily prune of cache copies of files deleted on the provider.
- Offline guarantee: when a provider is unreachable each drive switches to a read-only view of its completely
  downloaded files; pending uploads continue after reconnect.
