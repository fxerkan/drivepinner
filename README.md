<p align="center"><img src="assets/logo.svg" width="96" alt=""></p>

<h1 align="center"><img src="assets/wordmark.svg" width="300" alt="DrivePinner"></h1>
<p align="center"><b>Pin every drive, even offline.</b><br>
Google Drive, OneDrive, Dropbox, iCloud Drive and any <a href="https://rclone.org">rclone</a> remote as plain folders on your Mac —
with real "available offline" pinning and no File Provider freezes.</p>
<p align="center"><a href="https://drivepinner.fxerkan.com/docs/en/index.html">Documentation</a> · <a href="https://drivepinner.fxerkan.com/docs/en/getting-started.html">Getting started</a> · <a href="https://drivepinner.fxerkan.com/docs/en/add-drive.html">Add a drive</a> · <a href="https://drivepinner.fxerkan.com/docs/en/troubleshooting.html">Troubleshooting</a></p>

---

## Why

Since the cloud clients moved to Apple's File Provider framework, many Macs with big drives see `fileproviderd`
at 100% CPU, a frozen Finder, and Open/Save dialogs that hang (see the threads in
[docs/problem.md](docs/problem.md)). DrivePinner replaces the vendor apps with an rclone mount served by
[FUSE-T](https://www.fuse-t.org) (no kernel extension, requests served in parallel, so a slow download
does not stall Finder) and adds what rclone lacks on its own.

| | Vendor clients (File Provider) | DrivePinner |
|---|---|---|
| Several providers in one place | one app per provider | one app, one folder (`~/DrivePinner`) |
| Available offline | yes | yes, pins are kept warm daily |
| No network at boot or mid-session | depends on client | **guaranteed**: switches to a read-only view of downloaded files in ~10 s, back automatically |
| Spotlight indexing load | every item | none |
| Scriptable | no | CLI + local web API |

## Features

- **Pin anything offline** from Finder (right-click), the web UI, or `drivepinner pin <path>`; badges show what is local.
- **Offline guarantee**: when the network drops (sleep, Wi-Fi change) the drive folder stays mounted: apps keep their
  folder, downloaded files stay readable and new edits upload after reconnect. If the provider is unreachable at
  start (or the mount fails) the folder shows a read-only view of files that are *completely* downloaded; partial
  files are never shown as zeros. Verified by `tests/offline_e2e.sh`.
- **All drives in one place**: explorer, offline list, activity and statistics across every drive. Online-only drives
  (e.g. a work OneDrive) never keep offline copies.
- **Web UI** (http://127.0.0.1:5590): overview, explorer with thumbnails and folder sizes, offline list with
  missing-file diagnostics and retry, live transfers/upload queue/history, statistics, issues with plain-language hints,
  drives management, settings. Turkish and English, Auto/Light/Dark theme, collapsible sidebar, phone layout,
  optional LAN access (username + password, or a QR code link).
- **Add-drive wizard**: sign in to Google Drive, OneDrive, Dropbox, Box, pCloud, iCloud Drive, S3, WebDAV, SFTP or any
  rclone backend from the web UI ([docs](https://drivepinner.fxerkan.com/docs/en/add-drive.html)).
- **Analyze**: space per drive or across all drives, large files, junk, duplicates, compare, search
  ([docs](https://drivepinner.fxerkan.com/docs/en/analyze.html)).
- **Sync jobs**: copy, mirror or two-way sync between folders on any drives, hourly/daily/weekly, with a dry-run
  preview and a delete limit ([docs](https://drivepinner.fxerkan.com/docs/en/copy-move-compare.html#sync-jobs)).
- **WebDAV shares**: serve a drive folder to Finder, the Files app or other devices on your network, with its own
  password ([docs](https://drivepinner.fxerkan.com/docs/en/mobile-lan.html#webdav-shares)).
- **Menu bar** status that follows the menu bar theme; native notifications.

## Install

Requirements: macOS 13+, [FUSE-T](https://www.fuse-t.org), the official
[rclone](https://rclone.org/downloads/) binary (Homebrew's build has no mount support), Python 3.

```sh
git clone https://github.com/fxerkan/drivepinner && cd drivepinner
./install.sh                               # builds the app, installs agents, migrates GDPin if present
```

Then open DrivePinner from the menu bar and click **Add drive**: pick the service, sign in on its website, choose a
folder — no Terminal needed ([step by step](https://drivepinner.fxerkan.com/docs/en/add-drive.html)). Existing rclone remotes can be added the same way,
or from the command line with `drivepinner add-drive <remote:> [name] [mount]`.

`./install.sh --uninstall` removes the app and agents; your cache, config and cloud data stay.

## Docker / Linux / CasaOS

DrivePinner also runs on a Linux server or NAS (Raspberry Pi included) as a container: every drive becomes a folder
on the host, with the same pinning, offline guarantee, web UI and add-drive wizard. Images for `linux/arm64` and
`linux/amd64`: [`fxerkan/drivepinner`](https://hub.docker.com/r/fxerkan/drivepinner).

```sh
curl -O https://raw.githubusercontent.com/fxerkan/drivepinner/main/docker/compose.yaml
docker compose -f compose.yaml up -d    # open http://<host>:5590/ and create your DrivePinner account
```

The compose file carries CasaOS metadata, so it can be installed as a CasaOS app; drives appear under
`/DATA/DrivePinner`. The web UI asks for a username and password (created on the first visit). Signing in to a
provider works from any browser, a phone included: the wizard shows the expected "can't be reached" page and asks you
to paste its address. Details, differences from the Mac version and security notes: [Docker guide](https://drivepinner.fxerkan.com/docs/en/docker.html).

## CLI

```text
drivepinner drives | start | stop | restart | pin <path> | unpin <path> | status [<path>] | list | warm | refresh
drivepinner add-drive <remote:> [name] [mount] [--online-only] | remove-drive <id>
drivepinner open|link <path> | selfcheck | gui
```

## How it works

`core/service.py` runs one rclone RC server and mounts every drive through it (`vfs-cache-mode full`). Pinning reads
files into the VFS cache and the daily job re-reads them so LRU eviction never drops them. When a cloud mount
cannot be created (no network at start) a connectivity probe per provider mounts `rclone mount <cache> --read-only
--files-from <complete files>` instead, and swaps to the cloud mount once the provider answers. A cloud mount that is
up is never swapped on a network drop.
The RC password lives in the Keychain and is passed through the environment, never on the command line.

## License

MIT
