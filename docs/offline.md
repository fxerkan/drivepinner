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
- **N updating** (blue): files that are new or changed in the cloud are being downloaded; nothing to do. A file that
  fails is tried again after 5, 10, 20… minutes.
- **N missing** (orange): these files failed three times in a row, or the drive is offline. Click either badge to see
  the files, 20 per page. Each file has
  **Download again**, **Ignore** (it no longer counts as missing), **Remove the cached copy** (only for an older or
  partly downloaded copy; files with edits waiting for upload are never touched), **Open location** (Explorer) and
  **Show in Finder**. **Download all** and **Ignore all** act on every missing file of the item; **N ignored — show**
  lists the ignored files, where you can stop ignoring one or clear the list.
- Temporary and lock files (`~$x.docx`, `.~lock.x#`, `x.tmp.123.ab12`, `.swp`, `.DS_Store`, `._x`) never count as
  missing.
- **Remove** makes the item online-only again and deletes its copies from the cache right away (files with edits
  waiting for upload stay until they are uploaded).

### Keep one folder online-only inside an offline folder

Right-click a folder or file inside an offline folder › **Make online-only** (or **Online only** next to it in
Explorer). Only that item becomes online-only and its copies leave the cache; everything else, including files and
folders added later, stays offline. Make it available offline again to undo the exception. Exceptions are kept in
`~/.config/drivepinner/excludes.txt`.

The **Offline** page lists them under **Online-only exceptions**, with the offline folder each one is inside.

### Files you opened but did not make offline

Opening a file that is not offline leaves a temporary copy in DrivePinner's cache, often only the part that was read.
Explorer shows it as **On this Mac** or **Partly downloaded · size on disk**. These copies are not offline files: Finder
does not mark them, and they are removed after the number of days set in **Settings**. To remove them now, click
**Online-only** next to the file or folder, or use **Select** and **Online-only** for several. Nothing changes in the
cloud, and offline files, open files and edits waiting for upload are kept. Filter by **On this Mac** to see only these
files, how much space they take and the folder they are in.

### Change many items at once

Tick the boxes next to offline items and exceptions on the **Offline** page (**Select all** picks every offline
item; the box in the exceptions header picks every exception). A bar shows **Make offline (N)** for the ticked
exceptions and **Make online-only (N)** for the ticked offline items; the second asks for a second click.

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

When the network drops while the drive is mounted (the Mac sleeps, Wi-Fi changes), the folder **stays mounted**:
apps keep the folder they save into, downloaded files open as usual and new edits upload when the connection is back.
Opening a file that was never downloaded fails with an error instead of waiting.

If a provider cannot be reached when DrivePinner starts (or the mount fails), the drive's folder shows a **read-only
view of the files that are completely downloaded**. Partly downloaded files are never shown as empty files. When the
provider answers the cloud folder takes its place.

## Online-only drives

Turn on **Online-only** for a drive (in the add-drive wizard or on the Drives page) and DrivePinner never keeps
offline copies of it — useful for a large work drive or a shared Mac. Files still open normally while you are online.

![Drives](img/drives.png)
