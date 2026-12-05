# I replaced Google Drive for desktop on my Mac. Finder stopped freezing.

*How I built DrivePinner: rclone + FUSE-T, real "available offline", and files that still open when the Wi-Fi is gone.*

My Google Drive holds about 1.5 TB and ~700k items. On macOS that meant `fileproviderd` at 40–85% CPU, screenshots that showed up a minute late, and Finder windows that hung while I waited for a folder to list. Restarting Drive helped for a day.

I'm not the only one. OneDrive users report Finder hangs on macOS Tahoe 26.4.1, Microsoft is rebuilding its Mac sync engine, Apple's own developer forum has a File Provider regression thread for macOS 26.1, and Dropbox users saw Finder freeze for minutes after the File Provider switch. Links at the end.

## What was actually wrong

`sample fileproviderd` showed the time going into `FPDDomainIndexer` → Spotlight indexing of every Drive item. When the Spotlight index was dropped, macOS re-indexed all 700k items. Excluding Drive from Spotlight helped for twenty minutes, then it was back.

The File Provider model puts every item of every cloud into one system daemon and one index. With a big drive, that daemon becomes the bottleneck for the whole Finder.

## The approach

Take File Provider out of the path:

- **rclone** talks to the cloud (Google Drive, OneDrive, Dropbox, S3, 70+ backends).
- **FUSE-T** serves the mount without a kernel extension and handles requests in parallel, so one slow download doesn't block Finder.
- **rclone's VFS cache** (`--vfs-cache-mode full`) keeps opened files on disk.

That part is known. What rclone doesn't give you is the Drive-for-desktop experience: "make available offline", a status you can trust, and a Finder menu. So I wrote that layer and called it **DrivePinner**.

## Pinning without a pin feature

rclone has no pin. DrivePinner reads a pinned folder once so every file lands in the VFS cache, then re-reads it daily so the cache's LRU eviction never drops it. Unchanged files are not downloaded again. A Finder Sync extension adds "Make available offline" to the right-click menu and a green badge to pinned items.

## The part I didn't expect: offline

My requirement was simple: if a file says "offline", it must open without internet. I tested it before trusting it, and rclone failed in two ways:

1. **No network at boot → no mount at all.** rclone must look up the Drive root folder ID before it mounts, so with the cable out nothing in the cache is reachable.
2. **Network lost mid-session → a read of a file that isn't cached blocks for ~3 minutes** (the Drive pacer backs off ~16 s per try, the VFS downloader retries 10 times), and the process can't even be killed. That's exactly the Finder freeze I wanted to get rid of.

Shorter timeouts didn't fix (2). So DrivePinner probes each provider every few seconds. When the provider is unreachable, it swaps the drive folder to a **read-only mount of rclone's own cache**, filtered to files that are completely downloaded (rclone keeps a small JSON record per cached file with the downloaded byte ranges, so partial files are left out instead of showing up as zeros). When the connection is back, the cloud mount returns.

The test script cuts the "network" by killing a local proxy:

```
PASS switched to offline view in 9 s
PASS cached files readable offline, checksums match
PASS not-downloaded file hidden offline
PASS back online in 13 s
PASS no network at start: offline view mounted
```

A file saved just before the network dropped stays visible offline (rclone marks it dirty) and uploads by itself after reconnect.

## One place for every cloud

Each cloud account is a "drive". You add one from the web UI: pick the service by its logo, sign in on the provider's own page, and DrivePinner answers rclone's setup questions for you — no Terminal. I added my personal OneDrive next to Google Drive this way. DrivePinner mounts all drives and links them under `~/DrivePinner`. The local web UI shows every drive together: explorer with thumbnails and folder sizes, offline list with the reason a file is missing and a retry button, live transfers and upload queue, statistics, quota per drive, cloud-to-cloud copy, duplicates and large-file finder. A work OneDrive can be marked online-only so nothing company-related is copied to the laptop.

It also works from the phone on the same network (token + QR code), in Turkish and English, light and dark.

## Results on my Mac

- Finder lists Drive folders immediately; no `fileproviderd` load from Drive.
- 14 offline items, 21 GB local, all opening without internet.
- The RC password is kept in the Keychain and passed through the environment, not the command line.

## Try it

DrivePinner (v0.9, "Pin every drive, even offline.") is open source (MIT): **github.com/fxerkan/drivepinner**. You need FUSE-T and the official rclone binary (Homebrew's build has no mount support). `./install.sh` sets everything up and migrates an older setup.

Feedback and issues are welcome, especially from people with large OneDrive or Dropbox libraries.

---

References: [OneDrive hangs on Tahoe 26.4.1](https://learn.microsoft.com/en-us/answers/questions/5873033/onedrive-hangs-macos-tahoe-26-4-1) · [Making OneDrive on Mac faster](https://techcommunity.microsoft.com/blog/onedriveblog/making-mac-onedrive-faster-and-more-reliable/4516506) · [File Provider v3 regression, macOS 26.1](https://developer.apple.com/forums/thread/806709) · [fileproviderd 100% CPU](https://discussions.apple.com/thread/254632512) · [Dropbox Finder freeze](https://www.dropboxforum.com/discussions/101001016/slow-app-startup-on-macos-after-updating-dropbox-to-file-provider/757070) · [rclone: always available offline](https://forum.rclone.org/t/vfs-cache-granularity-windows-always-available-offline/17691)
