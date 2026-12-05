<p><img src="../assets/wordmark.svg" width="200" alt="DrivePinner"></p>

# Offline files

Cloud folders show every file, but a file is downloaded only when you open it. Make a folder **available offline**
and DrivePinner keeps a complete, up-to-date copy on this Mac that opens without internet.

## Make a folder available offline

1. Open **Explorer** and go to the folder (or right-click it in Finder › **Make available offline**).
2. Click **Make offline** next to it.

![Explorer](img/explorer-folder.png)

DrivePinner downloads every file in the background; **Offline** shows the progress per item.

![Offline](img/offline.png)

- **Offline** (green): every file is on this Mac in its newest version.
- **N missing**: some files are not downloaded yet or changed in the cloud. Click it to see which. Each file has
  **Download again**, **Ignore** (it no longer counts as missing), **Remove the cached copy** (only for an older or
  partly downloaded copy; files with edits waiting for upload are never touched), **Open location** (Explorer) and
  **Show in Finder**. **Download all** and **Ignore all** act on every missing file of the item; **N ignored — show**
  lists the ignored files, where you can stop ignoring one or clear the list.
- Temporary and lock files (`~$x.docx`, `.~lock.x#`, `x.tmp.123.ab12`, `.swp`, `.DS_Store`, `._x`) never count as
  missing.
- **Remove** makes the item online-only again; the copies age out of the cache.

### Badges in Finder

- A drive's own folder (its mount point and its entry in `~/DrivePinner`) carries the **provider badge**: a rounded
  square in the provider's colour with a white glyph (Google Drive triangle, OneDrive cloud, Dropbox box, a plain
  cloud for other drives).
- Items you made available offline carry the **offline badge**: a green circle with a white tick.
- Finder shows one badge per item: on a drive's own folder the provider badge wins, even when the whole drive is
  offline; the folders and files inside it show the green tick.

Every night (Settings › Cache and sync › Daily offline refresh) DrivePinner re-checks offline items; unchanged files
are not downloaded again.

## Without internet

If a provider cannot be reached (no network, or the mount fails), the drive's folder switches to a **read-only view
of the files that are completely downloaded** within about 10 seconds. Partly downloaded files are never shown as
empty files. When the connection is back the cloud folder returns and edits made just before the network dropped are
uploaded.

## Online-only drives

Turn on **Online-only** for a drive (in the add-drive wizard or on the Drives page) and DrivePinner never keeps
offline copies of it — useful for a large work drive or a shared Mac. Files still open normally while you are online.

![Drives](img/drives.png)
