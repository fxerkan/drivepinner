#!/usr/bin/env bash
# End-to-end offline guarantee test, fully isolated from the live DrivePinner (own config/cache/ports/mounts).
# Runs on macOS (FUSE-T) and Linux / inside the Docker image (kernel FUSE); bash 3.2 compatible.
# The "network" is a local CONNECT proxy that the test kills and restarts.
#   tests/offline_e2e.sh <remote:path> <file1> [file2...]     files relative to <remote:path>, read while online
#   E2E_PROVIDER=dropbox   provider type of the remote (default drive)
#   E2E_WRITE=1            also: write a file, cut the network before it uploads, read it offline, reconnect and
#                          check that it reached the provider (needs a writable test folder; the file is deleted)
# Checks: online read -> network lost mid-session -> the cloud mount stays (same checksums, writable, no hang)
#         -> network back (uploads continue) -> service restarted with no network (read-only offline view at boot).
set -u
REMOTE=$1; shift; FILES=("$@")
HERE=$(cd "$(dirname "$0")" && pwd); CORE=$HERE/../core
export DRIVEPINNER_ROOT=${E2E_ROOT:-/tmp/dp-e2e} DRIVEPINNER_PORT_BASE=${E2E_PORT_BASE:-6500} HTTPS_PROXY=http://127.0.0.1:18090
export DRIVEPINNER_CONTAINER=0   # the isolated instance never takes over the container's web port or token
MNT=$DRIVEPINNER_ROOT/mnt
PROV=${E2E_PROVIDER:-drive}
fail=0; ok() { echo "PASS $*"; }; bad() { echo "FAIL $*"; fail=1; }
if command -v timeout >/dev/null; then T() { timeout "$@"; }; else T() { perl -e 'alarm shift; exec @ARGV' "$@"; }; fi
if command -v md5sum >/dev/null; then MD5=(md5sum); else MD5=(md5 -q); fi
real() { python3 -c 'import os,sys;print(os.path.realpath(sys.argv[1]))' "$1"; }
read_only() {  # is the mount at $1 read-only?
  if [[ -r /proc/self/mountinfo ]]; then awk -v m="$1" '$5==m && $6 ~ /^ro(,|$)/ {f=1} END {exit !f}' /proc/self/mountinfo
  else mount | grep -q " on $1 .*read-only"; fi
}
unmount() { if command -v fusermount3 >/dev/null; then fusermount3 -uz "$1"; else umount -f "$1"; fi; } 2>/dev/null
st() { python3 -c 'import json,sys;print(json.load(open(sys.argv[1])).get("e2e",{}).get("mode",""))' $DRIVEPINNER_ROOT/config/state.json 2>/dev/null; }
wait_mode() { for i in $(seq 1 ${2:-60}); do [[ "$(st)" == "$1" ]] && return 0; sleep 1; done; return 1; }
proxy_up() { python3 $HERE/proxy.py 18090 >/dev/null 2>&1 & PROXY=$!; sleep 0.5; }
proxy_down() { kill $PROXY 2>/dev/null; wait $PROXY 2>/dev/null; }
svc_up() { python3 $CORE/service.py >> $DRIVEPINNER_ROOT/svc.out 2>&1 & SVC=$!; }
svc_down() { kill $SVC 2>/dev/null; for i in $(seq 1 30); do kill -0 $SVC 2>/dev/null || break; sleep 1; done; }
sums() { for f in "${FILES[@]}"; do s=$(T 20 "${MD5[@]}" "$MNT/$f" 2>/dev/null) && echo "${s%% *}" || echo "ERR $f"; done; }
RCLONE=$(python3 -c "import sys;sys.path.insert(0,'$CORE');import common;print(common.rclone_bin())")

rm -rf $DRIVEPINNER_ROOT; mkdir -p $DRIVEPINNER_ROOT/config $MNT
MNT=$(real $MNT)
printf '[{"id":"e2e","remote":"%s","name":"E2E","provider":"%s","mount":"%s"}]\n' "$REMOTE" "$PROV" "$MNT" > $DRIVEPINNER_ROOT/config/drives.json
trap 'svc_down; proxy_down; unmount $MNT' EXIT

proxy_up; svc_up
wait_mode online 120 && ok "cloud mount online" || { bad "never came online"; exit 1; }
ONLINE=$(sums); echo "$ONLINE" | grep -q ERR && bad "online read" || ok "online read (${#FILES[@]} files)"
UNREAD=$(ls -p $MNT | grep -v / | grep -vxF -f <(printf '%s\n' "${FILES[@]}") | head -1)   # a file never downloaded

if [[ "${E2E_WRITE:-}" == 1 ]]; then
  WNAME="dp-e2e-pending-$$.txt"; WTEXT="written offline-pending by offline_e2e.sh at $(date +%s)"
  printf '%s\n' "$WTEXT" > "$MNT/$WNAME" && ok "wrote $WNAME into the cloud mount"
  proxy_down; PROXY_CUT_FOR_WRITE=1   # cut before the write-back delay ends: the upload must wait
fi

[[ -z "${PROXY_CUT_FOR_WRITE:-}" ]] && proxy_down
sleep 20   # several probes: the service must not swap the mount (apps would lose their folder)
[[ "$(st)" == online ]] && ok "cloud mount kept while the network is down" || bad "mount swapped to $(st)"
[[ "$(sums)" == "$ONLINE" ]] && ok "cached files readable offline, checksums match" || bad "offline checksums"
read_only "$MNT" && bad "folder became read-only" || ok "folder stays writable"
t0=$SECONDS; T 10 ls $MNT > /dev/null && ok "listing offline in $((SECONDS - t0)) s" || bad "listing hung"
if [[ -n "$UNREAD" ]]; then  # a file that was never downloaded must fail, not hang
  t0=$SECONDS; T 90 cat "$MNT/$UNREAD" > /dev/null 2>&1; rc=$?
  (( rc == 124 || rc == 142 )) && bad "reading not-downloaded $UNREAD hung" || ok "not-downloaded $UNREAD returned in $((SECONDS - t0)) s"
fi
if [[ -n "${WNAME:-}" ]]; then
  [[ "$(T 10 cat "$MNT/$WNAME" 2>/dev/null)" == "$WTEXT" ]] && ok "pending upload readable offline" || bad "pending upload not visible offline"
  # asked over the real network (no proxy): the file must not be on the provider yet
  LS=$(T 60 env -u HTTPS_PROXY "$RCLONE" lsf "$REMOTE" 2>/dev/null) || LS="ERR"
  if [[ "$LS" == ERR ]]; then bad "could not list $REMOTE directly"
  elif printf '%s\n' "$LS" | grep -qxF "$WNAME"; then bad "$WNAME reached the provider while offline"
  else ok "not on the provider while offline (checked directly)"; fi
fi

proxy_up; t0=$SECONDS
[[ "$(sums)" == "$ONLINE" ]] && ok "files readable after reconnect" || bad "read after reconnect"
if [[ -n "${WNAME:-}" ]]; then
  up=""; for i in $(seq 1 60); do
    [[ "$("$RCLONE" cat "${REMOTE%/}/$WNAME" 2>/dev/null)" == "$WTEXT" ]] && { up=1; break; }; sleep 2; done
  [[ -n "$up" ]] && ok "pending upload reached the provider after reconnect ($((SECONDS - t0)) s)" || bad "pending upload never arrived"
  "$RCLONE" deletefile "${REMOTE%/}/$WNAME" 2>/dev/null
fi

svc_down; proxy_down; svc_up
wait_mode offline && ok "no network at start: offline view mounted" || bad "offline at boot"
[[ "$(sums)" == "$ONLINE" ]] && ok "cached files readable with no network at boot" || bad "boot-offline checksums"

(( fail )) && printf '\nRESULT: FAIL\n' || printf '\nRESULT: ALL PASS\n'
exit $fail
