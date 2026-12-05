<p><img src="../assets/wordmark.svg" width="200" alt="DrivePinner"></p>

# Getting started

DrivePinner mounts your cloud drives as plain folders on your Mac (in `~/DrivePinner` and wherever you choose) and
keeps the folders you pick available offline. Everything is managed from one web page that only your Mac can open.

## 1. Open DrivePinner

Click the DrivePinner icon in the menu bar and choose **Open DrivePinner**, or open http://127.0.0.1:5590 in any
browser on this Mac.

![Overview](img/overview.png)

The **Overview** shows, from top to bottom:

1. **Add drive** — connects a new cloud account (see [Add a drive](add-drive.md)).
2. The status line: everything up to date, downloads in progress, or a drive that needs attention.
3. **Your drives**: one card per drive with its storage, what is kept on this Mac and the upload queue.
4. Speed, local cache, offline items, uploads and issues at a glance.

## 2. Find your way around

The sidebar on the left lists every page: **Explorer** (browse all drives), **Offline**, **Activity**,
**Analyze**, **Statistics**, **Issues**, **Drives** and **Settings**. The DrivePinner version is shown under the name.

- Click the panel icon next to the name to **collapse the sidebar** to icons; hover an icon to see its name.
  DrivePinner remembers your choice. On a phone the sidebar is replaced by tabs at the bottom.
- The **sun / moon** button at the top switches the theme: Auto, Light or Dark.
- **TR / EN** switches the language.

![Collapsed sidebar, dark theme](img/overview-dark-collapsed.png)

## 3. Browse your files

**Explorer** shows every drive. Open one to browse it — listing a folder never downloads its files.

![Explorer: drives](img/explorer-drives.png)

![Explorer: a folder](img/explorer-folder.png)

- Switch between table, list, icon and thumbnail views.
- **Group by** drive, type, date modified (today, this week, this month, older) or size; click a group header to fold
  it. The choice is remembered.
- Paths shown anywhere else in DrivePinner (Offline, Activity, Statistics, Issues, Analyze, search results) are links:
  a folder opens in Explorer, a file opens its folder with the file highlighted. The small Finder button next to them
  shows the item in Finder.

![A file opened from a link is highlighted](img/explorer-grouped-highlight.png)

## Bandwidth and pause

**Activity** shows what is uploading and downloading right now, the transfer history and running jobs. Use the
**Speed limit** menu at the top to limit the speed (for example on a slow or metered connection) or **Pause** to stop
all transfers until you press **Resume**. The same limit is in **Settings › rclone › Bandwidth limit**.

![Activity](img/activity.png)

## Versions

**Settings › About** lists the versions of DrivePinner, rclone, FUSE-T, macOS and Python — include them when you
report a problem.

![About](img/settings-about.png)
