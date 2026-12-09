#!/usr/bin/env bash
# run_final_c220g5.sh — c220g5 counterpart of run_final.sh: the c220g5 data in Fig 1–5 re-run at the
# SAME sample counts as the c220g1 final runs (CLAUDE.md "FINAL RUNS"), on one node, one session.
#   tmux new -d -s final5 'bash ~/Heart/hertzbleed/defense/scripts/run_final_c220g5.sh 2>&1 | tee ~/final5.log'
# Calibration (Fig 2) is run separately first (rapl-pkg-calib-c220g5-*): it picks PL1 and the pins.
# PL1 = 45 W/pkg (the c220g5 operating point used throughout); this node's f_cap at 45 W ≈ ratio 18
# (pkg0 1.88 GHz, pkg1 2.00 GHz) ⇒ pins 15..19 = f_cap−3 .. f_cap+1, as on c220g1 (16..20 around 19).
# STEPS="p3a p3b" runs a subset. Each data dir is committed locally right after its step.
set -uo pipefail
HB=$(cd "$(dirname "$0")" && pwd)
DATA=$(cd "$HB/../data" && pwd)
D=$(date +%m%d)
PL1=${PL1:-45}
STEPS=${STEPS:-"regime micro p3a p3b"}
commit() { (cd "$DATA" && git add "$1" && git commit -q -m "c220g5 final: $(basename "$1")" -- "$1" && echo "committed $1") || echo "commit of $1 failed"; }
step() { echo "=== $(date -Is) START $1"; }

for s in $STEPS; do
  case $s in
  regime)   # Fig 1: 12 PL1 points × 6 rounds × 100 iters (c220g1: same counts; c220g5 window sits higher)
    step regime; o=$DATA/regime-c220g5-$D
    OUT=$o PL1S="85 60 55 52 49 46 43 40 37 34 31 28" ROUNDS=6 bash "$HB/regime_sweep.sh"; commit "$o" ;;
  micro)    # Fig 3: 8 pairs × 50 trials (HWP_REQUEST); τ at f_cap PL1, a tighter cap, and stock
    step micro; l=$DATA/pstate-latency-c220g5-$D; t=$DATA/dvfs-tau-c220g5-$D
    LAT=$l TAU=$t PAIRS="8:22 22:8 14:22 22:14 22:30 30:8 8:20 20:8" TAU_PL1S="$PL1 40 stock" \
      bash "$HB/phase2_micro.sh"; commit "$l"; commit "$t" ;;
  p3a)      # Fig 4: Class 2, 10 configs × 10 rounds, round-robin
    step p3a; o=$DATA/matrix-c220g5-final-1-$D
    RAPL="$PL1 $PL1" OUT=$o ROUNDS=10 \
      DEFENSES="none pin_15 pin_16 pin_17 pin_18 pin_19 prand_8_30 prand_8_18 turbo_off pin_min" \
      bash "$HB/final_matrix.sh"; commit "$o" ;;
  p3b)      # Fig 5: Class 4 noise, 10 rounds, own `none`
    step p3b; o=$DATA/matrix-c220g5-final-2-$D
    RAPL="$PL1 $PL1" OUT=$o ROUNDS=10 \
      DEFENSES="none noise_1000 noise_10000 noise_30000 noise_100000" \
      bash "$HB/final_matrix.sh"; commit "$o" ;;
  esac
done
echo "=== $(date -Is) ALL_FINAL_C220G5_DONE"
