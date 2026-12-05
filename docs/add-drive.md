<p><img src="../assets/wordmark.svg" width="200" alt="DrivePinner"></p>

# Add a drive

DrivePinner connects cloud accounts for you: you sign in on the provider's own website, answer a question or two, and
the drive appears as a folder. No Terminal and no rclone commands.

## 1. Start the wizard

Click **Add drive** — at the top of the sidebar, on the Overview or on the Drives page.

## 2. Pick a service

![Pick a service](img/add-drive-1-provider.png)

| Service | How you connect |
|---|---|
| Google Drive, OneDrive, Dropbox, Box, pCloud | Sign in on the provider's website (browser) |
| iCloud Drive | Apple ID + password, then Apple's two-factor code |
| S3 (AWS, Cloudflare R2, Wasabi, MinIO, …) | Access key + secret key |
| WebDAV (Nextcloud, ownCloud, …), SFTP | Server address + login |
| Other service | Any of the 50+ services rclone supports; DrivePinner shows the fields it needs |

**Already set up on this Mac** lists connections you made earlier with rclone that are not a DrivePinner drive yet;
picking one skips straight to step 6.

## 3. Check what access is requested

![Access](img/add-drive-2-access.png)

Every provider page explains what DrivePinner asks for and why. Sign-in details stay on this Mac in rclone's
configuration file (`~/.config/rclone/rclone.conf`); DrivePinner never sends them anywhere else, never shows them and
never writes them to a log.

For Google Drive and OneDrive you can also choose **which account** to use:

- **Account e-mail (optional)** fills in the account on the sign-in page.
- **Use a different account** (on by default) makes the provider ask which account to use, instead of silently using
  the one your browser is already signed in to.

## 4. Sign in

![Sign in](img/add-drive-3-sign-in.png)

1. Click **Sign in with …**. A new browser tab opens the provider's sign-in page.
2. Sign in and approve the access.
3. When the tab says *Success*, close it and return to DrivePinner — it continues by itself.

**Sign in with …** is a normal link, so pop-up blockers do not stop it. You can also use **Copy the sign-in link** and
paste it into the browser you want. The link only works on this Mac and only once.

For key or password based services, a form appears instead:

![Connection details](img/add-drive-4-details.png)

## 5. Answer the provider's questions

Some providers need a choice before they can connect — OneDrive asks which drive to use (personal, business or a
SharePoint site), Google Drive asks about shared drives, iCloud asks for the two-factor code. DrivePinner shows each
question as a simple form. OneDrive drives are listed by name and type (OneDrive Personal, OneDrive for Business,
SharePoint library) with their owner; the account's own drive comes first and is preselected, and drives the account
cannot open are not offered. Technical IDs are only under **Details**.

If a choice does not work (for example *This drive can't be opened* — the drive does not belong to the account you
signed in with), the step offers **Back** (choose something else), **Try again**, **Sign in with a different account**
and **Cancel**. The error text from the provider is under **Technical details**. Cancel removes the half-made
connection.

![Question](img/add-drive-5-question.png)

## 6. Choose a name and a folder

![Name and folder](img/add-drive-6-folder.png)

- **Name**: how the drive is called in Finder and in DrivePinner.
- **Folder on this Mac**: by default `~/DrivePinner/<name>`. It must be empty or new.
- **Online-only**: never keep copies of this drive on this Mac (see [Offline files](offline.md#online-only-drives)).

Click **Add drive**. DrivePinner mounts it and shows the progress; big drives can take a minute the first time.

![Ready](img/add-drive-7-ready.png)

## If something goes wrong

| Message | What to do |
|---|---|
| *Your organisation must approve DrivePinner first* | Work/school Microsoft accounts can block new apps. Ask IT to grant admin consent for "rclone" in Microsoft Entra ID, or use a personal account. |
| *Sign-in was cancelled* | Access was not approved on the provider's page. Click **Try again** and choose Allow. |
| *Sign-in took too long* | The sign-in page was open for more than 10 minutes. Start again. |
| *Another sign-in is still running* | Only one sign-in can run at a time (port 53682). Close other `rclone config` windows. |
| *Choose another folder* | The folder is not empty or another drive uses it. |
| *This drive can't be opened* | The drive does not belong to the signed-in account. Click **Back** and choose another drive, or **Sign in with a different account**. |
| *No access with this account* | The account may not open what you chose. Choose something else or sign in with another account. |
| Google Drive asks about *rclone's shared client_id* | Google is retiring rclone's shared app ID. Answering **Yes** works for now; for heavy use create your own client ID ([rclone guide](https://rclone.org/drive/#making-your-own-client-id)). |
