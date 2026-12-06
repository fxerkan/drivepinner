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

Google Drive has two more options on this page:

- **This is a Shared Drive (team drive)** — leave it off for *My Drive*. When it is on, you choose the Shared Drive
  after signing in.
- **Use my own Google client ID.** When [DrivePinner's Google app](#drivepinners-google-app) is configured, new
  Google drives use it automatically and this option is not needed (your own client ID still overrides it). Without
  either, DrivePinner signs in through rclone's shared Google client ID. Many people use it at the same time, so Google often slows it down
  (*rate limit*), and rclone retires it during 2026. Your own client ID is free and takes about five minutes:
  1. Open [Google Cloud Console](https://console.cloud.google.com/projectcreate) and create a project (any name).
  2. **APIs & Services › Library**: enable the **Google Drive API**.
  3. **OAuth consent screen**: choose **External**, fill in the app name and your e-mail, and add your own Google
     account under **Test users** (or publish the app).
  4. **Credentials › Create credentials › OAuth client ID**, application type **Desktop app**.
  5. Paste the **Client ID** and **Client secret** into the two fields and continue.

  At sign-in Google says *Google hasn't verified this app* — choose **Continue**, it is your own app. While the app
  is in *Testing*, Google asks you to sign in again after 7 days; publishing it (*In production*) avoids that. More
  detail: [rclone's guide](https://rclone.org/drive/#making-your-own-client-id).

  A Google drive that is already added can switch later: **Drives › Use my own client ID** (or **Google sign-in app**
  when DrivePinner's Google app is configured) asks for the two values or uses DrivePinner's app, signs in again and
  reconnects the drive. Files, folders and offline copies stay as they are.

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

Most connections need no questions: DrivePinner answers the technical ones itself (Google Drive's shared client ID,
advanced options, replacing a token it has just received). Some providers still need a real choice — a OneDrive work
or school account chooses what to connect (its own OneDrive or a SharePoint site), a Shared Drive is picked from a
list, iCloud asks for the two-factor code. DrivePinner shows each question as a simple form. OneDrive drives are listed by name and type (OneDrive Personal, OneDrive for Business,
SharePoint library) with their owner; the account's own drive comes first and is preselected, and drives the account
cannot open are not offered. Technical IDs are only under **Details**.

If a choice does not work (for example *This drive can't be opened* — the drive does not belong to the account you
signed in with), the step offers **Back** (choose something else), **Try again**, **Sign in with a different account**
and **Cancel**. The error text from the provider is under **Technical details**. Cancel removes the half-made
connection.

Every step has **Back** and **Continue**; **Cancel** is separate. **Back** on a question shows the previous question
again with your answer selected; before the first question it returns to the sign-in or connection-details step.

![Question](img/add-drive-5-question.png)

## 6. Choose a name and a folder

![Name and folder](img/add-drive-6-folder.png)

- **Name**: how the drive is called in Finder and in DrivePinner.
- **Folder on this Mac**: by default `~/DrivePinner/<name>`. It must be empty or new.
- **Online-only**: never keep copies of this drive on this Mac (see [Offline files](offline.md#online-only-drives)).

Click **Add drive**. DrivePinner mounts it and shows the progress; big drives can take a minute the first time.

![Ready](img/add-drive-7-ready.png)

## DrivePinner's Google app

DrivePinner can sign in to Google Drive through its own Google OAuth app (a *Desktop app* client in DrivePinner's
Google Cloud project) instead of rclone's shared client ID. Your drive then does not share Google's rate limits with
everyone else who uses rclone, and nothing changes in how your data is handled: the app runs only on your device and
the sign-in stays in rclone's configuration file there (see the
[privacy policy](https://fxerkan.github.io/drivepinner/privacy.html)).

- **New Google drives** use DrivePinner's app automatically when it is configured. **Use my own Google client ID**
  still overrides it.
- **Existing Google drives** keep the client they were added with. To switch one: **Drives › Google sign-in app ›
  Use DrivePinner's Google app**, then sign in again. Files, folders and offline copies stay as they are.
- **Set it yourself** (for example your own app for a whole team): `drivepinner set-google-client <client_id>
  <client_secret>` writes `~/.config/drivepinner/oauth_clients.json` (readable only by you) and works without
  rebuilding the app; `drivepinner set-google-client "" ""` removes it. Docker: set the environment variables
  `DRIVEPINNER_GOOGLE_CLIENT_ID` and `DRIVEPINNER_GOOGLE_CLIENT_SECRET`. Per Google, the secret of a desktop app
  client is not confidential (rclone ships its own the same way).

> [!NOTE]
> **While Google's verification of DrivePinner's app is pending**, the sign-in page shows *Google hasn't verified
> this app*. This is expected: choose **Advanced › Go to DrivePinner (unsafe)** to continue. Until verification
> completes, Google also limits the app to 100 users in total; if sign-in says the app has reached its user cap, use
> your own client ID (step 3) for now.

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
| *Almost there — waiting for Google* / *Google Drive is rate-limiting requests* | Google is slowing down rclone's shared client ID. Nothing to do: DrivePinner retries by itself (15 s, 30 s, 60 s … at most every 5 minutes) and the drive shows *Connecting* meanwhile. To avoid it for good, use [DrivePinner's Google app](#drivepinners-google-app) or your own client ID (step 3, or **Drives › Use my own client ID**). |
