#!/usr/bin/env bash
# gl_sched dry run (-n): ratio fixed at R (start=floor=R), log every would-be step-down trip with the
# core's last 5 samples (MHz, real sample length, busy), 4 attack batches at 45 W/pkg. Variant tag $1,
# extra gl_sched launcher prefix $2 (e.g. "chrt -f 50" for real-time priority).
set -u
H=~/Heart/hertzbleed/defense; S=$H/scripts/hbctl.sh; O=$H/data/dip-probe-c220g5-1217; V=${1:-D}; PRE=${2:-}; R=${R:-15}
BIN=$H/../06-circl/circl/dh/sidh/POC_ATTACK/sike_local
$S quiet >/dev/null; $S rapl-set-pkg 45 45 >/dev/null
echo 0 | sudo tee /sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost >/dev/null
trap '$S hwp-reset >/dev/null; $S rapl-restore >/dev/null' EXIT
sudo $PRE $H/tools/gl_sched -s $R -f $R -o $O/gl_traj_$V.csv -n $O/trips_$V.csv -p $O/.pid > $O/exit_$V.txt &
sleep 1
for b in 1 2 3 4; do "$BIN" $(( (b+1) % 2 )) 1 2 300 100 > /dev/null 2>&1; done
sudo kill -TERM $(cat $O/.pid); wait; cat $O/exit_$V.txt; echo "trips: $(($(wc -l < $O/trips_$V.csv)-1))"
