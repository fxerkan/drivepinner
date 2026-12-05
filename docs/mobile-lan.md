<p><img src="../assets/wordmark.svg" width="200" alt="DrivePinner"></p>

# Phone and LAN access

Open DrivePinner from your phone (or another computer) on the same Wi-Fi to check transfers, browse files, open them
in the provider's website or make folders available offline.

## Turn it on

1. On the Mac, open **Settings › Phone & LAN access**.
2. Turn on **Allow access from the local network**.
3. In **Settings › Account**, create a username and password (on the Mac itself). Other devices sign in with it.
4. Or scan the QR code with your phone's camera: the link contains a secret and signs the phone in directly.

![LAN access](img/lan-settings.png)

Every request from another device needs a signed-in session (30 days) or the secret link; the Mac's own browser
never asks. **Sign out** is in the sidebar (on a phone: **More**) and in Settings › Account; **Change password** signs
out every other device. **New secret link** makes all old links stop working. Forgot the password: run
`drivepinner reset-account` on the Mac and create a new account in Settings.

## On the phone

<p><img src="img/phone-overview.png" width="300" alt="Phone overview"> <img src="img/phone-explorer.png" width="300" alt="Phone explorer"></p>

The page adapts to the phone: tabs at the bottom, larger buttons, light or dark like your phone.

Some things are only possible on the Mac itself: adding or removing drives, revealing files in Finder and creating a
new secret link.

## WebDAV shares

**Drives › WebDAV shares** serves a drive folder over WebDAV, so Finder (Go › Connect to Server, ⌘K), the Files app on
iPhone/iPad (⋯ › Connect to Server) and most file managers can open it like a network drive.

1. Click **Choose a folder…**, pick the drive and folder, leave **Read-only** on unless other devices should change
   files, then click **Share**.
2. DrivePinner shows the address, a user name and a random password. **The password is shown only once**: save it
   in your password manager. It is kept in the macOS Keychain and never shown again; **New password** makes another
   one (the old one stops working).

![WebDAV shares](img/webdav-shares.png)

- While **Phone & LAN access** is off, a share only listens on this Mac (`127.0.0.1`). Turn LAN access on and the
  shares are reachable from other devices on your network; turn it off and they go back to this Mac only.
- Shares come back by themselves after a restart. A share of a drive that is offline starts when the drive is
  online again.
- Files are read from and written to the cloud directly (no offline copy is used). **Stop sharing** ends the share
  and deletes its password.
- Shares can only be created on the Mac itself, not from the phone.

## Safety

- Works only on your local network; DrivePinner is never reachable from the internet. WebDAV shares use plain HTTP
  with their own password: use them on networks you trust.
- Turn it off when you do not need it.
