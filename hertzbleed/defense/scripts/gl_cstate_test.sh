#!/usr/bin/env bash
# Is the c220g5 gl_warm ratchet caused by idle-state exits on lightly loaded cores?
# Real gl_warm sequence (daemon from 30, 60 s warm-up attack load killed by timeout, then 2 batches),
# 3× with C-states as normal (N) and twice with C-states held off via cpu_dma_latency=0 (C). 45 W/pkg.
set -u
H=~/Heart/hertzbleed/defense; S=$H/scripts/hbctl.sh; O=$H/data/dip-probe-c220g5-1217
BIN=$H/../06-circl/circl/dh/sidh/POC_ATTACK/sike_local
$S quiet >/dev/null; $S rapl-set-pkg 45 45 >/dev/null
trap '$S hwp-reset >/dev/null; $S rapl-restore >/dev/null' EXIT
one() { local v=$1
  echo 0 | sudo tee /sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost >/dev/null
  sudo $H/tools/gl_sched -o $O/gl_traj_$v.csv -T $O/trips_$v.csv -p $O/.pid > $O/exit_$v.txt &
  while [[ ! -s $O/.pid ]]; do sleep 0.1; done
  timeout 60 "$BIN" 0 1 2 300 100000 > /dev/null 2>&1
  "$BIN" 0 1 2 300 100 > /dev/null 2>&1; "$BIN" 1 1 2 300 100 > /dev/null 2>&1
  sudo kill -TERM $(cat $O/.pid); wait; rm -f $O/.pid
  awk -F, -v v=$v 'NR>1 && $5==1 {n++; if($1>60000){m++}} END{printf "%s steps %d, after warm-up %d; ", v, n, m}' $O/gl_traj_$v.csv
  cat $O/exit_$v.txt; $S hwp-reset >/dev/null; sleep 5; }
one N1; one N2; one N3
[[ ${ONLY_N:-} ]] && { echo CSTATE_TEST_DONE; exit 0; }
sudo python3 -c 'import os,struct,time; f=os.open("/dev/cpu_dma_latency",os.O_WRONLY); os.write(f,struct.pack("i",0)); time.sleep(10**6)' &
sleep 1
one C1; one C2
sudo pkill -f cpu_dma_latency
echo CSTATE_TEST_DONE
