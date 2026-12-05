<p><img src="../assets/wordmark.svg" width="200" alt="DrivePinner"></p>

# Analyze

**Analyze** shows what takes space and helps you clean up. Everything here only reads, except deleting junk, which
always asks first.

## Space

Pick **All drives** to compare your drives side by side, or a single drive. Click a block to go into a folder; the
path at the top takes you back.

![All drives](img/analyze-all-drives.png)

Switch between **Treemap** and **Sunburst** (the inner ring is the current folder's items, the outer ring their
contents).

![Sunburst](img/analyze-sunburst.png)

Folder sizes come from the provider and are computed in the background; the chart updates by itself. For All drives,
a whole account's size is its used storage.

## Large files and junk

Scan a drive once (or every drive) to list its largest files and clutter: `.DS_Store`, `._*`, Office `~$` lock files,
`Thumbs.db` and empty files. Choose **All drives** to see the results of every scanned drive together. Each file name
opens its folder in Explorer.

![Large files and junk](img/analyze-large-junk.png)

Select junk and press **Delete**: DrivePinner shows exactly what will be removed and refuses deletes above the safety
limit (Settings › Safety & scans).

## Duplicates

Identical files across all scanned drives: same content (hash) when the providers share a hash type, otherwise same
name and size.

![Duplicates](img/analyze-duplicates.png)

## Search every drive

Type at least two letters: results appear instantly from folders DrivePinner has already listed; **Search in the
cloud** also asks every online drive.

![Search](img/analyze-search.png)
