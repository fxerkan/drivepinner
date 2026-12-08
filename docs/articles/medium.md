# My Mac's Finder apps froze because of Google Drive, so I built mine

![Before: Finder frozen and fileproviderd at 85% CPU. After: every drive in Finder, pinned and available offline.](https://drivepinner.fxerkan.com/articles/finder-froze/cover.png)

*An open-source way to use Google Drive, OneDrive and Dropbox on macOS without File Provider freezes, with real "available offline" folders and a sync status you can actually see.*

My Google Drive holds about 1.5 TB and roughly 700k items. On my MacBook that meant:

- `fileproviderd` at 40–85% CPU most of the day, and the fans with it.
- Finder windows that hung for seconds while a Drive folder listed, and stuttered even while I was only scrolling.
- Screenshots and saved files that appeared in Drive a minute later, with no way to see what was syncing, what was stuck, or why.
- "Available offline" that I could not trust: on a plane, files I had opened last week were suddenly not there.

Restarting Drive helped for a day. I'm not the only one: OneDrive users report Finder hangs on macOS Tahoe 26.4.1, Microsoft is rebuilding its Mac sync engine, Apple's developer forum has a File Provider regression thread for macOS 26.1, and Dropbox users saw Finder freeze for minutes after the File Provider switch. Links are at the end.

## What was actually wrong

`sample fileproviderd` showed the time going into `FPDDomainIndexer`: Spotlight indexing of every Drive item. When the Spotlight index was dropped, macOS re-indexed all 700k items. Excluding Drive from Spotlight helped for twenty minutes, then it was back.

The File Provider model puts every item of every cloud account into one system daemon and one index. With a big drive, that daemon becomes the bottleneck for the whole Finder, and the cloud apps show you very little about what it is doing.

## The approach: take File Provider out of the path

- **rclone** talks to the cloud: Google Drive, OneDrive, Dropbox, S3 and 70+ other backends.
- **FUSE-T** serves each drive as a normal folder without a kernel extension. It handles requests in parallel, so one slow download doesn't block Finder, and scrolling a big folder stays smooth.
- **rclone's VFS cache** keeps opened files on disk.

![DrivePinner architecture: Finder → FUSE-T (NFS) → rclone mount with VFS cache → Google Drive, OneDrive, Dropbox and 70+ backends; the DrivePinner service probes each provider and swaps in a read-only offline view.](https://drivepinner.fxerkan.com/articles/finder-froze/arch.png)

That part is known. What rclone doesn't give you is the Drive-for-desktop experience: "make available offline", a status you can trust, and a Finder menu. So I wrote that layer and called it **DrivePinner** ("Pin every drive, even offline.").

## Offline that really works

My one hard requirement: if a file says "offline", it must open without internet. I tested it before trusting it, and plain rclone failed in two ways:

1. **No network at boot → no mount at all.** rclone must look up the Drive root folder ID before it mounts, so with the cable out nothing in the cache is reachable.
2. **Network lost mid-session → a read of a file that isn't cached blocks for about 3 minutes** (the Drive pacer backs off, the VFS downloader retries 10 times), and the process can't even be killed. That is exactly the Finder freeze I wanted to get rid of.

So DrivePinner does two things:

- **Pinning.** Right-click a file or folder in Finder → "Make available offline". DrivePinner downloads it into the cache and re-reads it daily so the cache never evicts it. A green badge marks pinned items.
- **An offline view.** DrivePinner probes each provider every few seconds. When the provider is unreachable, it swaps the drive folder to a read-only mount of rclone's own cache, filtered to files that are completely downloaded (rclone keeps a small JSON record per cached file with the downloaded byte ranges, so partial files are left out instead of showing up as zeros). When the connection is back, the cloud mount returns, and files saved meanwhile upload by themselves.

![What happens when the network drops: online → offline view in about 9 s → back online in about 13 s.](https://drivepinner.fxerkan.com/articles/finder-froze/offline-flow.png)

The test script cuts the "network" by killing a local proxy:

```
PASS switched to offline view in 9 s
PASS cached files readable offline, checksums match
PASS not-downloaded file hidden offline
PASS back online in 13 s
PASS no network at start: offline view mounted
```

## Before and after, in milliseconds

I measured DrivePinner on the same MacBook and the same Google Drive (about 700k items), with a small script that opens, reads and lists through the mounted folder. I didn't keep stopwatch numbers from the Google Drive app back then, so the "before" column is what I saw every day, not a benchmark.

![Before vs. after table](https://drivepinner.fxerkan.com/articles/finder-froze/timings.png)

- **Open a pinned file:** 81 ms (median of 10), the whole 1.6 MB file in 85 ms. Before: it often stalled for seconds.
- **Scrolling a folder** (list + read the details of all 195 items, which is what Finder does while you scroll): 0.5 ms. Before: stutters and the spinning cursor.
- **A huge folder with 18,368 items:** 77 ms once it's known. The very first listing took 53 s, because the provider has to send the whole list, but only that one window waited; Finder and the other drives kept working.
- **Open a file that isn't downloaded yet:** 1.1 s, because it is downloaded on first open.
- **Save a 1 MB file:** 28 ms; the upload happens in the background. Before: files showed up in Drive about a minute later.
- **Background CPU:** no `fileproviderd` load from Drive anymore (it was 40–85%).

## Seeing what sync is doing

The thing I missed most in the vendor apps was visibility. DrivePinner has a local web UI (also usable from the phone on the same network) that shows every drive together:

- live transfers with speed, the upload queue, and a searchable activity history;
- the offline list, with the exact reason a file is missing and a retry button;
- issues in plain language instead of silent failures;
- quota and cache use per drive, statistics, and a menu bar icon that shows the state at a glance.

![Overview: every drive with its status, quota, local cache, offline items and upload queue.](https://drivepinner.fxerkan.com/articles/finder-froze/ui-overview.png)

![Offline: each pinned folder with how many files are ready on this Mac, and the exact files still missing.](https://drivepinner.fxerkan.com/articles/finder-froze/ui-offline.png)

![Activity: live speed, the upload queue, jobs and a searchable history of every upload and download.](https://drivepinner.fxerkan.com/articles/finder-froze/ui-activity.png)

## One place for every cloud

Each cloud account is a "drive". You add one from the web UI: pick the service by its logo, sign in on the provider's own page, and DrivePinner answers rclone's setup questions for you, with no Terminal.

![Add a drive: pick the service by its logo and sign in on its own page.](https://drivepinner.fxerkan.com/articles/finder-froze/ui-wizard.png)

My personal OneDrive sits next to Google Drive this way, both under `~/DrivePinner`. A work drive can be marked online-only so nothing company-related is copied to the laptop.

![Explorer: browse every drive with sizes and offline status, and make any folder available offline.](https://drivepinner.fxerkan.com/articles/finder-froze/ui-explorer.png)

There is also an explorer with thumbnails and folder sizes, space analysis across all drives, duplicate and large-file finders, cloud-to-cloud copy, scheduled sync jobs, and a new **Organize** page: it suggests removing duplicate copies and junk, sorting loose files into folders, and merging look-alike folders like `Work` and `Work (1)`. It shows before/after numbers, and nothing changes until you review and approve; moves can be undone. An optional AI assistant (the local Claude Code CLI) can suggest where loose files belong; it only sees folder and file names, never contents.

![Analyze: what takes the space, folder by folder.](https://drivepinner.fxerkan.com/articles/finder-froze/ui-analyze.png)

![Organize: duplicates, junk, loose files and look-alike folders, with before/after numbers. Nothing changes until you approve.](https://drivepinner.fxerkan.com/articles/finder-froze/ui-organize.png)

*(File and folder names in the screenshots are replaced with sample names.)*

## Results on my Mac

- Finder lists Drive folders immediately and scrolls smoothly (0.5 ms for a 195-item folder); no `fileproviderd` load from Drive.
- Pinned folders open on a plane, and I can see what is cached before I leave.
- When something doesn't sync, the UI tells me which file and why.

## Try it

DrivePinner is free and open source (MIT): **github.com/fxerkan/drivepinner**. Docs: **drivepinner.fxerkan.com**.

- **Mac:** download the release, or run `./install.sh`. You need FUSE-T and the official rclone binary (Homebrew's build has no mount support).
- **Linux / home server:** a Docker image (`fxerkan/drivepinner`) with the same web UI runs on a Raspberry Pi or CasaOS.

The UI is in English and Turkish, light and dark. Feedback and issues are welcome, especially from people with large OneDrive or Dropbox libraries.

---

References: [OneDrive hangs on Tahoe 26.4.1](https://learn.microsoft.com/en-us/answers/questions/5873033/onedrive-hangs-macos-tahoe-26-4-1) · [Making OneDrive on Mac faster](https://techcommunity.microsoft.com/blog/onedriveblog/making-mac-onedrive-faster-and-more-reliable/4516506) · [File Provider v3 regression, macOS 26.1](https://developer.apple.com/forums/thread/806709) · [fileproviderd 100% CPU](https://discussions.apple.com/thread/254632512) · [Dropbox Finder freeze](https://www.dropboxforum.com/discussions/101001016/slow-app-startup-on-macos-after-updating-dropbox-to-file-provider/757070) · [rclone: always available offline](https://forum.rclone.org/t/vfs-cache-granularity-windows-always-available-offline/17691)
