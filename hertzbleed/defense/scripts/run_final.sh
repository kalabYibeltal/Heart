#!/usr/bin/env bash
# run_final.sh — ISPASS final runs on c220g1, chained (CLAUDE.md "FINAL RUNS + PAPER FIGURES").
#   tmux new -d -s final 'bash ~/Heart/hertzbleed/defense/scripts/run_final.sh 2>&1 | tee ~/final.log'
# Phase 1 regime → Phase 2 micro → Phase 3 parts 1–3 (round-robin, own `none` each) → cost.
# Each data dir is committed locally right after its phase (the user pushes).
# STEPS="p3a p3b" runs a subset. PL1 / pins from Phase 0 (35 W/pkg, f_cap ≈ ratio 19).
set -uo pipefail
HB=$(cd "$(dirname "$0")" && pwd)
DATA=$(cd "$HB/../data" && pwd)
D=$(date +%m%d)
PL1=${PL1:-35}
STEPS=${STEPS:-"regime micro p3a p3b p3c cost"}
commit() { (cd "$DATA" && git add "$1" && git commit -q -m "c220g1 final: $(basename "$1")" -- "$1" && echo "committed $1") || echo "commit of $1 failed"; }
step() { echo "=== $(date -Is) START $1"; }

for s in $STEPS; do
  case $s in
  regime)
    step regime; o=$DATA/regime-c220g1-$D
    OUT=$o PL1S="85 52 49 46 43 40 37 34 31 28 25 22" ROUNDS=6 bash "$HB/regime_sweep.sh"; commit "$o" ;;
  micro)
    step micro; l=$DATA/pstate-latency-c220g1-$D; t=$DATA/dvfs-tau-c220g1-$D
    LAT=$l TAU=$t TAU_PL1S="$PL1 30 stock" bash "$HB/phase2_micro.sh"; commit "$l"; commit "$t" ;;
  p3a)
    step p3a; o=$DATA/matrix-c220g1-final-1-$D
    RAPL="$PL1 $PL1" OUT=$o ROUNDS=10 \
      DEFENSES="none pin_16 pin_17 pin_18 pin_19 pin_20 prand_12_32 prand_12_19 turbo_off pin_min" \
      bash "$HB/final_matrix.sh"; commit "$o" ;;
  p3b)
    step p3b; o=$DATA/matrix-c220g1-final-2-$D
    RAPL="$PL1 $PL1" OUT=$o ROUNDS=10 \
      DEFENSES="none noise_1000 noise_10000 noise_30000 noise_100000 chunk14 pipeline14x8" \
      bash "$HB/final_matrix.sh"; commit "$o" ;;
  p3c)
    step p3c; o=$DATA/matrix-c220g1-final-3-$D
    RAPL="$PL1 $PL1" OUT=$o ROUNDS=10 DEFENSES="none blind validate" bash "$HB/final_matrix.sh"; commit "$o" ;;
  cost)
    step cost; o=$DATA/cost-c220g1-$D
    OUT=$o ROUNDS=10 ARMS="none chunk14 pipeline14x8 validate blind noise_1000 noise_10000 noise_30000 noise_100000 pin_16 pin_17 pin_18 pin_19 pin_20 prand_12_32 prand_12_19 turbo_off pin_min" \
      bash "$HB/cost_eval.sh"
    # ladder / chunk duration (Fig 3 marker): Go bench of the p751 ladder variants, stock RAPL
    (cd "$HB/../../06-circl/circl" && PATH=$PATH:/usr/local/go/bin go test -count=5 -run XXX \
       -bench LadderDefenses ./dh/sidh/internal/p751/ > "$o/ladder_bench.txt" 2>&1)
    commit "$o" ;;
  esac
done
echo "=== $(date -Is) ALL_FINAL_DONE"
