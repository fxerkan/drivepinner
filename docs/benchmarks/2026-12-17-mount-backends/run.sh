#!/bin/bash
# run.sh LABEL MODE   MODE: smb (FUSE-T SMB, fixed port) | nfs (rclone serve nfs + kernel NFS mount) ; EXTRA flags in $EXTRA
set -u
B=/private/tmp/claude-501/s/065174285745/scratchpad/bench; L=$1; MODE=$2
RCL=~/bin/rclone-fuse; REM=gdrive:_DrivePinnerBench/$L
M=$B/mnt/$L; C=$B/cache/$L; LOG=$B/logs/$L.log; STALL=$B/stall; RCP=55720; PX=58080
export HTTPS_PROXY=http://127.0.0.1:$PX
[ "${3:-}" = restart ] || rm -rf $C $B/nfsh-$L
mkdir -p $M $C $B/logs $B/mnt/${L}-alt
pgrep -f "proxy_stall.py $PX" >/dev/null || (python3 $B/proxy_stall.py $PX $STALL >/dev/null 2>&1 &)
if [ "${3:-}" = restart ]; then RESTARTING=1; else RESTARTING=0; rm -f $STALL; fi
[ $RESTARTING = 0 ] && {
# fresh copy on Drive (server-side): nothing of it is in this cache
$RCL purge $REM 2>/dev/null; $RCL copy gdrive:_DrivePinnerBench/src $REM --exclude "/big/**" --exclude "/small/**" --transfers 8
$RCL copy gdrive:_DrivePinnerBench/src/big $REM/big; $RCL copy gdrive:_DrivePinnerBench/src/small $REM/small --transfers 16
$RCL copyto gdrive:_DrivePinnerBench/src/big/buyuk.bin $REM/docs/stall.bin
}
COMMON=(--cache-dir $C --vfs-cache-mode full --vfs-cache-max-size 5G --vfs-write-back 1s --dir-cache-time 1000h --poll-interval 60s
  --vfs-read-chunk-streams 6 --vfs-read-chunk-size 128M --vfs-read-ahead 0 --file-perms 0600
  --contimeout 10s --timeout 30s --low-level-retries 2 --transfers 4 --rc --rc-addr 127.0.0.1:$RCP --rc-no-auth
  --log-file $LOG --log-level INFO ${EXTRA:-})
if [ $MODE = smb ] || [ $MODE = smbguard ]; then
  export CGOFUSE_LIBFUSE_PATH=/Applications/DrivePinner.app/Contents/Resources/lib/libdpfuse.dylib
  start() { $RCL mount $REM "$1" "${COMMON[@]}" --attr-timeout 30s --noappledouble --noapplexattr --volname Bench$L \
              -o backend=smb -o nobonjour --daemon; }
  if [ $RESTARTING = 1 ] && [ $MODE = smb ]; then pkill -9 -f "go-nfsv4 .*$M\$"; pkill -9 -f "rclone-fuse mount $REM $M "; sleep 2; start $B/mnt/${L}-alt; exit; fi
  # HangGuard (what the service does today): kill the server, force-unmount, mount again at the same path
  if [ $RESTARTING = 1 ]; then pkill -9 -f "go-nfsv4 .*$M\$"; pkill -9 -f "rclone-fuse mount $REM $M "; sleep 2; umount -f $M; start $M; (exec 9<$M/.drivepinner; sleep 86400) & exit; fi
  start $M
else
  start() { nohup $RCL serve nfs $REM --addr 127.0.0.1:53400 --nfs-cache-type disk --nfs-cache-dir $B/nfsh-$L "${COMMON[@]}" >/dev/null 2>&1 & }
  if [ $RESTARTING = 1 ]; then pkill -9 -f "serve nfs $REM "; sleep 2; start; exit; fi
  start; sleep 5
  /sbin/mount -t nfs -o port=53400,mountport=53400,vers=3,tcp,locallocks,hard,intr,actimeo=1,nobrowse 127.0.0.1:/ $M
fi
for i in $(seq 60); do mount | grep -q " on $M " && break; sleep 1; done
mount | grep " on $M " || { echo MOUNT FAILED; exit 1; }
# like the service (hold_handle, DP-63): keep one file open so FUSE-T never hands out file handle 0
[ $MODE != nfs ] && { touch $M/.drivepinner 2>/dev/null; (exec 9<$M/.drivepinner; sleep 86400) & }
python3 $B/bench.py $M $L http://127.0.0.1:$RCP/ $STALL "EXTRA='${EXTRA:-}' $B/run.sh $L $MODE restart"
# did every save reach Drive?
for f in docs/online/rapor.docx docs/online/tablo.xlsx docs/online/resim.png docs/online/belge.pdf docs/offline/rapor.docx docs/offline/tablo.xlsx docs/offline/belge.pdf; do
  $RCL cat $REM/$f | grep -aq EDIT7 && echo "remote OK $f" || echo "remote MISSING $f"; done | tee $B/results/$L.remote
$RCL cat $REM/docs/offline/resim.png | grep -aq EDIT8 && echo "remote OK png after stall" | tee -a $B/results/$L.remote
$RCL check $B/data/big $REM/copyin/big --one-way 2>&1 | tail -1 | tee -a $B/results/$L.remote
$RCL check $B/data/small $REM/copyin/small --one-way 2>&1 | tail -1 | tee -a $B/results/$L.remote
