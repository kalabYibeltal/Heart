#!/usr/bin/env bash
# Diagnose the c220g5 package-0 frequency dips that ratchet gl_warm (CLAUDE.md GL section).
# 45 W/pkg, HWP pinned at ratio 15 on every CPU (no daemon), 4 attack batches per variant:
#   A probe on cpu0 (as gl_sched)   B probe on a package-1 CPU   C as A + C-states off (cpu_dma_latency=0)
set -u
H=~/Heart/hertzbleed/defense; S=$H/scripts/hbctl.sh; O=$H/data/dip-probe-c220g5-1217
BIN=$H/../06-circl/circl/dh/sidh/POC_ATTACK/sike_local
P1CPU=$(for c in /sys/devices/system/cpu/cpu[0-9]*; do [[ $(cat $c/topology/physical_package_id) == 1 ]] && basename $c; done | sed 's/cpu//' | sort -n | head -1)
$S quiet >/dev/null; $S rapl-set-pkg 45 45 >/dev/null; $S hwp 15 >/dev/null
trap '$S hwp-reset >/dev/null; $S rapl-restore >/dev/null' EXIT
batches() { for b in 1 2 3 4; do "$BIN" $(( (b+1) % 2 )) 1 2 300 100 > /dev/null 2>&1; done; }
run() { local v=$1 c=$2; echo "== $v probe cpu $c $(date +%T)"
  sudo $H/tools/dip_probe -o $O/dips_$v.csv -r 15 -c $c > $O/exit_$v.txt & sleep 1; batches
  sudo pkill -TERM -x dip_probe; wait; cat $O/exit_$v.txt; }
run A 0
run B "$P1CPU"
exec 3> >(sudo python3 -c 'import os,struct,sys,time; f=os.open("/dev/cpu_dma_latency",os.O_WRONLY); os.write(f,struct.pack("i",0)); sys.stdin.read()')
sleep 1; echo "C-states held off: $(cat /sys/devices/system/cpu/cpu1/cpuidle/state*/usage | paste -sd' ')"
run C 0
exec 3>&-
echo "C-state usage after: $(cat /sys/devices/system/cpu/cpu1/cpuidle/state*/usage | paste -sd' ')"
echo DIP_PROBE_DONE
