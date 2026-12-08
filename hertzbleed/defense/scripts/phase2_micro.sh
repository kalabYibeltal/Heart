#!/usr/bin/env bash
# phase2_micro.sh — Phase 2 microbenchmarks on a non-HWP node (c220g1):
#  1. P-state transition latency (pstate_latency, IA32_PERF_CTL, passive+userspace, every other
#     CPU preset to the min ratio so an idle SMT sibling cannot lift the core)
#     → $LAT/lat_<A>_<B>.csv
#  2. DVFS reaction time τ to a data-dependent power step (dvfs_tau) at each PL1 in TAU_PL1S
#     → $TAU/pl1_<W>/{freq,power}.csv + summary.txt
#   LAT=... TAU=... TAU_PL1S="35 30" bash phase2_micro.sh
set -euo pipefail
HB=$(cd "$(dirname "$0")" && pwd)
MB=$HB/../microbench
: "${LAT:?}" "${TAU:?}"
CPU=${CPU:-4}; TRIALS=${TRIALS:-50}
PAIRS=${PAIRS:-"12:22 22:12 16:22 22:16 22:32 32:12 12:24 24:12"}
TAU_PL1S=${TAU_PL1S:-"35 30"}; TAU_TRANS=${TAU_TRANS:-50}; TAU_PHASE_MS=${TAU_PHASE_MS:-3000}
(cd "$MB" && make -s)
"$HB/hbctl.sh" quiet >/dev/null
meta() { { hostname; date -Is; uname -a; grep -m1 microcode /proc/cpuinfo; "$HB/hbctl.sh" status; lscpu; } > "$1/meta.txt" 2>&1; }
trap '"$HB/hbctl.sh" rapl-restore >/dev/null; "$HB/hbctl.sh" pstate-active >/dev/null' EXIT

mkdir -p "$LAT"; meta "$LAT"
lo=$(( (0x$(sudo rdmsr -p0 0xce) >> 40) & 0xff ))
"$HB/hbctl.sh" pstate-passive >/dev/null
for p in $PAIRS; do
  a=${p%:*}; b=${p#*:}
  "$HB/hbctl.sh" perfctl "$lo" >/dev/null
  echo "[$(date +%H:%M:%S)] latency $a -> $b on cpu$CPU"
  sudo "$MB/pstate_latency" "$CPU" "$a" "$b" "$TRIALS" > "$LAT/lat_${a}_${b}.csv" 2> "$LAT/lat_${a}_${b}.err"
done
"$HB/hbctl.sh" pstate-active >/dev/null

mkdir -p "$TAU"; meta "$TAU"
for w in $TAU_PL1S; do
  if [[ $w == stock ]]; then "$HB/hbctl.sh" rapl-restore >/dev/null
  else "$HB/hbctl.sh" rapl-set-pkg "$w" "$w" >/dev/null; fi
  echo "[$(date +%H:%M:%S)] dvfs_tau at PL1=$w"
  sleep 5; mkdir -p "$TAU/pl1_$w"
  sudo "$MB/dvfs_tau" --out "$TAU/pl1_$w" --phase-ms "$TAU_PHASE_MS" --trans "$TAU_TRANS" | tee "$TAU/pl1_$w/summary.txt"
  gzip -f "$TAU/pl1_$w/freq.csv" "$TAU/pl1_$w/power.csv"
done
echo PHASE2_DONE
