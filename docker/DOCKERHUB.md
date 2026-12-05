# DrivePinner

**Pin every drive, even offline.** Google Drive, OneDrive, Dropbox, Box, pCloud, S3, WebDAV, SFTP and any
[rclone](https://rclone.org) remote as plain folders on your Linux server, NAS or Raspberry Pi — with real
"available offline" pinning.

- **Offline guarantee**: when a provider is unreachable, its folder switches to a read-only view of the files that are
  completely downloaded (never half-files), and back automatically. Changes made just before the network dropped
  upload after reconnect.
- **Pin folders offline** from the web UI; pins are kept up to date daily.
- **Web UI** on port 5590: overview, explorer across all drives, offline list, activity, statistics, issues, analyze
  (space, duplicates, large files), sync jobs, add-drive wizard (sign in to Google/Microsoft/Dropbox from any browser,
  a phone included: the wizard shows what to copy and paste).
- **Username + password** sign-in for the web UI (created on the first visit), 30-day sessions, rate-limited logins.
- Drives are mounted with FUSE and shared with the host (`:rshared`), so other apps can use them.
- Images: `linux/arm64` (also the Raspberry Pi 5's 16K-page kernel) and `linux/amd64`, official rclone binary
  (checksum-verified), Debian slim.

## Compose

```yaml
services:
  drivepinner:
    image: fxerkan/drivepinner:latest
    container_name: drivepinner
    restart: unless-stopped
    stop_grace_period: 60s
    devices: [/dev/fuse]
    cap_add: [SYS_ADMIN]
    security_opt: [apparmor:unconfined]
    ports: ["5590:5590"]
    environment:
      TZ: Europe/Istanbul
      # DRIVEPINNER_USER: admin            # optional: create the web UI account up front,
      # DRIVEPINNER_PASSWORD: change-me    # otherwise the first visit asks you to create it
    volumes:
      - ./config:/config        # rclone/rclone.conf + DrivePinner settings
      - ./cache:/cache          # offline copies
      - type: bind
        source: /srv/drivepinner
        target: /drives
        bind: { propagation: rshared, create_host_path: true }
```

```sh
docker compose up -d
# open http://<host>:5590/ → "Create your DrivePinner account" → "Add drive"
```

A CasaOS-ready compose file (with app metadata) and full documentation: see the project on GitHub
(`docker/compose.yaml`; guide: https://fxerkan.github.io/drivepinner/docs/en/docker.html).

## Notes

- Runs as root with `CAP_SYS_ADMIN` and `/dev/fuse` (needed for FUSE mounts visible to the host). Only port 5590 is
  published; the web UI always requires signing in from outside the container.
- Forgot the password: `docker exec drivepinner drivepinner reset-account`, then create a new account on the next
  visit. An optional recovery token (`DRIVEPINNER_TOKEN` or `/config/drivepinner/web-token`) also signs in via
  `http://<host>:5590/?t=<token>`.
- Your `rclone.conf` (provider tokens) lives in the `/config` volume only, never in the image.
- `docker stop` unmounts every drive cleanly; keep `stop_grace_period: 60s`.
