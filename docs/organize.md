<p><img src="../assets/wordmark.svg" width="200" alt="DrivePinner"></p>

# Organize My Files

**Organize** builds a cleanup plan for your drives and shows what would change before anything happens. Nothing is
moved, merged or deleted until you tick the suggestions you want, press **Review & apply** and confirm.

## Suggestions

The plan is built from the [scan index](analyze.md#large-files-and-junk), so scan your drives first.

- **Duplicates**: identical files (same content hash). DrivePinner keeps the copy with the shortest path and suggests
  removing the others. Copies that only share name and size, or that sit on different drives (often a backup), are
  shown but not selected.
- **Junk & empty files**: `.DS_Store`, `Thumbs.db`, Office lock files and empty files.
- **Sort loose files**: files lying in a drive's root or in Downloads/Desktop go to a folder for their kind
  (images, PDFs, installers …). An existing folder such as *Photos* or *Pictures* is reused; otherwise a new one
  is created.
- **Merge look-alike folders**: `Work` and `Work (1)`, `Copy of Photos`, `Photos - kopya` … are merged into the one
  that holds the most files. A file that exists in both with different content is left where it is, never overwritten.

## Before and after

The top card compares space used, files, duplicate waste, loose files, junk and look-alike folders now and after the
selected suggestions. **Insights** point out the biggest kinds of files, very old large files and clutter.

## AI assistant (optional, Mac)

Turn on **AI assistant** to let the local [Claude Code](https://claude.com/claude-code) CLI suggest where loose files
belong. It receives only folder names, file counts and the names of loose files, never file contents. Its ideas
appear under **AI suggestions**, unselected, and only paths that really exist are kept. AI never suggests deleting.

## Safety

- Deletes respect the safety limit in **Settings** and go to the provider's trash where it has one.
- **Undo last organize** moves every moved file back.
- The work runs in the background and is listed in **Activity**.
