<p><img src="../assets/wordmark.svg" width="200" alt="DrivePinner"></p>

# Copy, move and compare

Copy or move files between folders and drives — even between different clouds. The work happens in the cloud
through rclone; nothing is downloaded to your Mac first.

## Copy or move

1. In **Explorer**, click **Select** and tick the files or folders.
2. Click **Copy to…** or **Move to…**.

![Select](img/copy-move-select.png)

3. Choose the destination drive and folder, then **Copy here** / **Move here**.

![Destination](img/copy-move-destination.png)

A move first shows how many files it will remove from the source and is refused above the safety limit
(Settings › Safety & scans). Progress is in **Activity › Jobs**; you can cancel a running job there.

## Compare two folders

Select exactly two folders in Explorer and click **Compare**, or open **Analyze › Compare** and choose folder A and
folder B (they may be on different drives). DrivePinner lists files only in A, only in B, different and identical.
Nothing is copied or deleted.

![Compare](img/compare-result.png)

Files are compared by hash when both drives use the same hash type, otherwise by size.

## Sync jobs

**Drives › Sync jobs** keeps two folders in step, on the same drive or on different clouds. Click **New sync job**,
choose the source and the destination folder, then:

- **Mode**
  - **Copy**: new and changed files go from the source to the destination; nothing is deleted.
  - **Mirror**: the destination becomes an exact copy of the source — files that are only in the destination are
    deleted.
  - **Two-way**: changes on either side go to the other one (new, changed and deleted files). The first run only
    copies: files missing on one side are copied to it and, when a file differs, the newer version wins.
- **Schedule**: manual only, every hour (at the minute you choose), every day or every week at a time. Missed runs
  (Mac asleep or off) run once when the Mac is back, not once per missed slot.
- **Max deleted files** (Mirror) / **Max deleted (%)** (Two-way): a run that would delete more stops before it
  changes anything and shows **Stopped by the delete limit**.

![Sync jobs](img/sync-jobs.png)

**Preview** does a dry run and lists what a run would add, change and delete — nothing is changed. **Run now** starts
a real run; both show their progress in the job row and in **Activity › Jobs**, where you can cancel them.
**History** lists every run (manual or scheduled, preview or real) with its result. When a drive of the job is
offline, the run is skipped and tried again at the next slot. Scheduled runs that fail or hit the delete limit send
a notification.
