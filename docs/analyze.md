<p><img src="../assets/wordmark.svg" width="200" alt="DrivePinner"></p>

# Analyze

**Analyze** shows what takes space and helps you clean up. Nothing changes until you confirm it.

## Space

Pick **All drives** to compare your drives side by side, or a single drive. Click a block to go into a folder; the
path at the top takes you back.

![All drives](img/analyze-all-drives.png)

Switch between **Treemap** and **Sunburst** (the inner ring is the current folder's items, the outer ring their
contents).

![Sunburst](img/analyze-sunburst.png)

Folder sizes come from the provider and are computed in the background; the chart updates by itself. For All drives,
a whole account's size is its used storage.

**All / On disk / Online only** separates what is really stored on this computer from what is only on the drive, with
the total of each. *On disk* is measured from the local files: offline items plus temporary copies of files you opened,
whatever is marked offline. A file that was only partly read counts with the part that is here. The measurement runs at
start and every 10 minutes; the reload button starts a new one.

## Large files and junk

Scan a drive once (or every drive) to list its largest files and clutter: `.DS_Store`, `._*`, Office `~$` lock files,
`Thumbs.db` and empty files. Choose **All drives** to see the results of every scanned drive together. Each file name
opens its folder in Explorer. The same filter works here: *On disk* lists files completely stored on this computer,
*Online only* the rest.

![Large files and junk](img/analyze-large-junk.png)

Select junk and press **Delete**: DrivePinner shows exactly what will be removed and refuses deletes above the safety
limit (Settings › Safety & scans).

## Duplicates

Identical files and folders across all scanned drives: same content (hash) when the providers share a hash type,
otherwise same name and size. A folder counts as a copy when it holds exactly the same files.

1. **Choose the copy that stays.** *Keep* sets a rule for every group: shortest path, deepest folder, newest, oldest,
   the offline copy, or the copy in a folder you trust. Click a copy to choose differently for one group.
2. **Look at them.** Copies are shown side by side with folder, date and badges. Images up to 10 MB show a thumbnail by
   themselves; **Preview** shows PDFs, Office files, videos, text and folder contents. Previews of cloud files are read
   into a temporary folder and do not stay on this computer, except the small picture. Pictures need macOS.
3. **Choose what happens to the others.** *Delete*, or *Move to "_Duplicates"* on the same drive, which **Organize ›
   Undo last organize** can put back.
4. Press **Remove the others** on one group, or tick several and press **Review**.

**Keep all** hides a group for good; **Show hidden groups** brings them back.

Right before each change DrivePinner asks the provider for both copies again. If one has changed, is missing or has an
edit waiting for upload, nothing is removed. One run never deletes more files than the safety limit.

![Duplicates](img/analyze-duplicates.png)

## Search every drive

Type at least two letters: results appear instantly from folders DrivePinner has already listed; **Search in the
cloud** also asks every online drive.

![Search](img/analyze-search.png)
