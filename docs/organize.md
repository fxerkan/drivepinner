<p><img src="../assets/wordmark.svg" width="200" alt="DrivePinner"></p>

# Organize My Files

**Organize** builds a cleanup plan for your drives and shows what would change before anything happens. Nothing is
moved, merged or deleted until you tick the suggestions you want, press **Review & apply** and confirm.

## Suggestions

The plan is built from the [scan index](analyze.md#large-files-and-junk), so scan your drives first.

The **i** next to every suggestion explains what happens, what you gain, what to watch for and how to undo it. At the
start only system leftovers are ticked.

- **Duplicates**: the same chooser as in [Analyze](analyze.md#duplicates): pick the copy that stays, preview, then delete
  the others or set them aside.
- **Junk & empty files**: one suggestion per type and folder: system leftovers (`.DS_Store`, `Thumbs.db`), Office lock
  files, and empty files. Open the list and untick any file you want to keep. Empty files that tools need by name
  (`__init__.py`, `.gitkeep` …) are never listed, and a file that has content by now is left alone.
- **Sort loose files**: files lying in a drive's root or in Downloads/Desktop go to a folder for their kind
  (images, PDFs, installers …). An existing folder such as *Photos* or *Pictures* is reused; otherwise a new one
  is created. Nothing is compressed or deleted. **Other folder…** changes the destination, and single files can be
  unticked. The path of a moved file changes, so programs that use the old path will not find it.
- **Merge look-alike folders**: `Work` and `Work (1)`, `Copy of Photos`, `Photos - kopya` … are merged into the one
  that holds the most files. A file that exists in both with different content is left where it is, never overwritten.

## Before and after

The top card compares space used, files, duplicate waste, loose files, junk and look-alike folders now and after the
selected suggestions. **Insights** are shortcuts: each card opens its list or the confirmation for exactly those files.
Click a file type, or *Big and untouched*, to list its biggest files and move or delete them.

## AI assistant (optional, Mac)

Turn on **AI assistant** to let the local [Claude Code](https://claude.com/claude-code) CLI suggest where loose files
belong. It receives only folder names, file counts and the names of loose files, never file contents. Its ideas
appear under **AI suggestions**, unselected, and only paths that really exist are kept. AI never suggests deleting.

## Safety

- Deletes respect the safety limit in **Settings** and go to the provider's trash where it has one.
- Files are checked again at the provider before they are deleted; what changed since the scan is left alone.
- **Undo last organize** moves every moved file back, also copies set aside in `_Duplicates`.
- The work runs in the background and is listed in **Activity**.
