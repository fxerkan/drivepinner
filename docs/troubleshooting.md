<p><img src="../assets/wordmark.svg" width="200" alt="DrivePinner"></p>

# Troubleshooting

## Issues page

**Issues** collects errors from rclone and DrivePinner in plain language, grouped so a repeated error is one line
with a count. Long web addresses in rclone's messages are shortened to the server and the start of the path.
File paths in an error are links to the file in Explorer (or a search when the file is gone).

Only issues under **Needs attention** turn the menu bar icon red and send a notification: an expired sign-in, full
storage, or an edit that has not reached the cloud for an hour. Others are listed under **DrivePinner is working on it**
and are retried automatically. An issue moves to *Resolved automatically* when its file was transferred after all, or
when it has not come back for a day. To be alerted about every error, change **Settings › Alert me about**.

Each issue offers **Ignore** (hidden until it happens again), **Ignore similar** (this kind of message is always set
aside; **Stop ignoring** undoes it), **Open file** (Explorer) and **Show in Finder**. Messages that are not a problem —
for example *source file is being updated*: the file changed while it was uploading and DrivePinner uploads it again
once it stops changing — and the ones you ignored are collected under the collapsed *Resolved automatically*.

![Issues](img/issues.png)

**Clear list** hides the current errors; new ones appear again.

## A drive is offline or shows an error

Open **Drives**. Each drive with a problem has a **health** section with its state, the reason and the last errors
from the logs, and a **Retry** button that remounts it.

![Drives](img/drives.png)

| What you see | Usually means | What to do |
|---|---|---|
| *Offline — showing downloaded files* | No connection to the provider | Wait: the cloud folder returns by itself when the connection is back. |
| *Connecting — … is rate-limiting requests. Retrying in … s* | The provider limits requests for a while (Google: rclone's shared client ID, `403 rateLimitExceeded`) | Nothing: DrivePinner retries with growing pauses (at most 5 minutes) and the drive comes online by itself. For Google Drive, **Drives › Use my own client ID** avoids the shared limit ([how](add-drive.md#3-check-what-access-is-requested)). |
| *Your … storage is full* | The provider's quota is used up | Free up space or upgrade the plan, then **Retry**. |
| *token expired*, *invalid_grant* | The sign-in was revoked or expired | Remove the drive and add it again with **Add drive** (your files are not touched). |
| *FUSE-T unavailable, using rclone NFS* | FUSE-T is not installed or not loaded | Install FUSE-T from fuse-t.org and restart DrivePinner. |
| *file name is disallowed* | The provider refuses names like `desktop.ini` or `.DS_Store` | Rename or delete the file; it stays on this Mac until then. |
| Finder shows a generic server icon for a drive | macOS has no custom icons for network volumes | Expected: DrivePinner marks drive folders with the provider's badge instead (see [Offline files › Badges in Finder](offline.md#badges-in-finder)). |

## Versions and logs

**Settings › About** shows the versions of DrivePinner, rclone, FUSE-T, macOS and Python; **Settings › System**
shows where the logs are (`~/Library/Logs/DrivePinner`). Include both when you report a problem.

![Settings](img/settings.png)
