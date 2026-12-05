<p><img src="../assets/wordmark.svg" width="200" alt="DrivePinner"></p>

# Encrypted folders

An encrypted folder is a drive whose files are encrypted on this Mac before they are uploaded (rclone *crypt*). The
cloud only ever stores scrambled file names and contents; on your Mac you see normal files.

## Create one

1. Open **Drives** and scroll to **Add encrypted folder**.
2. **Stored in**: choose the drive and folder that will hold the encrypted files.
3. **New sub-folder** (optional): a new folder for them, e.g. `Private`.
4. Choose a **name**, a **folder** on this Mac (optional) and a **password** (at least 8 characters), twice.
5. Click **Create encrypted drive**.

![Encrypted folder](img/encrypted-folder.png)

The new drive appears like any other drive and can be made available offline.

## Keep the password safe

Without the password the files cannot be decrypted — DrivePinner cannot recover it. rclone keeps it obscured in
`rclone.conf` on this Mac; it is never shown or logged. Store it in your password manager.
