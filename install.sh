#!/bin/zsh
# DrivePinner installer: builds/installs DrivePinner.app, writes the LaunchAgents, migrates a GDPin install.
#   ./install.sh            install or update
#   ./install.sh --uninstall  stop and remove agents + app (cache, config and cloud data are kept)
# Needs: FUSE-T (https://www.fuse-t.org), an rclone build with mount support (official rclone.org binary,
# not Homebrew's) and Python 3. Drives are added afterwards in the web UI (Add drive) or with `drivepinner add-drive`.
set -euo pipefail
cd "${0:A:h}"
APP=/Applications/DrivePinner.app
BIN="$APP/Contents/MacOS/DrivePinner"
LA="$HOME/Library/LaunchAgents"
P=com.fxerkan.drivepinner
UID_=$(id -u)
ROLES=(service web queue daily sync menubar selfcheck)

say() { print -P "%F{blue}==>%f $*"; }
stop_agents() {  # bootout is asynchronous: wait until each job is really gone (the service unmounts first)
  for l in "$@"; do
    launchctl bootout "gui/$UID_/$l" 2>/dev/null || true
    for i in {1..60}; do launchctl print "gui/$UID_/$l" >/dev/null 2>&1 || break; sleep 1; done
  done
}

if [[ "${1:-}" == "--uninstall" ]]; then
  stop_agents ${ROLES/#/$P.}
  rm -f $LA/$P.*.plist
  pluginkit -r "$APP/Contents/PlugIns/DrivePinnerFinder.appex" 2>/dev/null || true
  rm -rf "$APP" "$HOME/bin/drivepinner"
  say "DrivePinner removed (kept ~/.config/drivepinner, ~/Library/Caches/DrivePinner)"; exit 0
fi

# ---- prerequisites
[[ -e /usr/local/lib/libfuse-t.dylib ]] || { print "FUSE-T missing: install it from https://www.fuse-t.org"; exit 1; }
RCLONE=""
for r in "$HOME/bin/rclone-fuse" /usr/local/bin/rclone /opt/homebrew/bin/rclone; do
  [[ -x "$r" ]] && "$r" version 2>/dev/null | grep -q "go/tags:.*cmount" && { RCLONE=$r; break; }  # Homebrew builds lack cmount
done
[[ -n "$RCLONE" ]] || { print "rclone with mount support missing: get the official build from https://rclone.org/downloads/"; exit 1; }
say "rclone: $RCLONE ($("$RCLONE" version | head -1))"

# ---- app
say "building DrivePinner.app"
./app/build.sh --install

# ---- GDPin -> DrivePinner
OLD=(com.fxerkan.gdrive-mount com.fxerkan.gdrive-dash com.fxerkan.gdrive-pin com.fxerkan.gdpin-queue
     com.fxerkan.gdpin-menubar com.fxerkan.gdpin-selfcheck)
if [[ -e /Applications/GDPin.app || -e $LA/com.fxerkan.gdrive-mount.plist ]]; then
  say "migrating from GDPin"
  stop_agents $OLD
  pkill -f "GDPin.app/Contents/MacOS/GDPin" 2>/dev/null || true
  for i in {1..20}; do mount | grep -q " on $HOME/GoogleDrive " || break; sleep 1; done
  umount -f "$HOME/GoogleDrive" 2>/dev/null || true
  BK="$HOME/.config/drivepinner/gdpin-backup-$(date +%Y%m%d%H%M%S)"; mkdir -p "$BK"
  for l in $OLD; do [[ -e $LA/$l.plist ]] && mv $LA/$l.plist "$BK/"; done
  pluginkit -r /Applications/GDPin.app/Contents/PlugIns/GDPinFinder.appex 2>/dev/null || true
  [[ -e /Applications/GDPin.app ]] && mv /Applications/GDPin.app "$BK/"
  for w in "$HOME/Library/Services/GDPin"*.workflow(N); do mv "$w" "$BK/"; done
  "$BIN" migrate
  print "   old agents, app and Quick Actions moved to $BK"
fi

# ---- LaunchAgents
plist() {  # plist <role> <extra xml> [args...]
  local role=$1 extra=$2; shift 2
  local args="<string>$BIN</string>"; for a in "$@"; do args+="<string>$a</string>"; done
  cat > "$LA/$P.$role.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$P.$role</string>
  <key>AssociatedBundleIdentifiers</key><array><string>$P</string></array>
  <key>ProgramArguments</key><array>$args</array>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
    <key>DRIVEPINNER_RCLONE</key><string>$RCLONE</string></dict>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/DrivePinner/$role.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/DrivePinner/$role.log</string>
  $extra
</dict></plist>
EOF
}
mkdir -p "$HOME/Library/Logs/DrivePinner" "$HOME/.config/drivepinner/queue"
H=$(python3 -c 'import json,os;s=json.load(open(os.path.expanduser("~/.config/drivepinner/settings.json")));print(s.get("dailyHour",3),s.get("dailyMinute",30))' 2>/dev/null || echo "3 30")
plist service  "<key>RunAtLoad</key><true/><key>KeepAlive</key><true/><key>ThrottleInterval</key><integer>30</integer>" service
plist web      "<key>RunAtLoad</key><true/><key>KeepAlive</key><true/><key>ThrottleInterval</key><integer>10</integer>" web
plist queue    "<key>QueueDirectories</key><array><string>$HOME/.config/drivepinner/queue</string></array>" queue
plist daily    "<key>LowPriorityIO</key><true/><key>StartCalendarInterval</key><dict><key>Hour</key><integer>${H% *}</integer><key>Minute</key><integer>${H#* }</integer></dict>" daily
plist sync     "<key>LowPriorityIO</key><true/><key>StartInterval</key><integer>300</integer>" sync-due   # scheduled sync jobs
plist menubar  "<key>RunAtLoad</key><true/><key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict><key>LimitLoadToSessionType</key><string>Aqua</string><key>ProcessType</key><string>Interactive</string>" menubar
plist selfcheck "<key>RunAtLoad</key><true/>" selfcheck 90
mkdir -p "$HOME/.config/drivepinner"
printf 'running\n' > "$HOME/.config/drivepinner/service.state"
stop_agents ${ROLES/#/$P.}
for r in $ROLES; do launchctl enable "gui/$UID_/$P.$r" 2>/dev/null || true; launchctl bootstrap "gui/$UID_" "$LA/$P.$r.plist" ||
  launchctl print "gui/$UID_/$P.$r" >/dev/null; done  # the web watchdog may have loaded the service meanwhile

# ---- CLI
mkdir -p "$HOME/bin"
print -r -- "#!/bin/zsh
exec \"$BIN\" \"\$@\"" > "$HOME/bin/drivepinner"; chmod +x "$HOME/bin/drivepinner"

say "DrivePinner installed: http://127.0.0.1:5590  ·  CLI: drivepinner  ·  folder: ~/DrivePinner"
