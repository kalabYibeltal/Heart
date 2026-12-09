#!/usr/bin/env bash
# run_class1.sh — "Class 1 additions" (CLAUDE.md, 2026-12-09), chained, node-agnostic.
#   tmux new -d -s class1 'bash ~/Heart/hertzbleed/defense/scripts/run_class1.sh 2>&1 | tee ~/class1.log'
# c220g5: PL1=45 (default). c220g1: PL1=35 NODE=c220g1.
#  leak  : round-robin matrix none / blind / projrand / validate, 10 rounds × 100 iters, PL1/pkg
#          → data/matrix-<node>-class1-<date>/
#  cost  : single-request honest Decapsulate at stock RAPL, same arms, 10 × 100 → data/cost-<node>-class1-<date>/
#  mask  : masked-F_p² microbenchmark + op counts + Go bench of the ladder variants (incl. projrand)
#          → data/masking-<node>-<date>/
# STEPS="leak cost mask" runs a subset. Each data dir is committed locally right after its step.
set -uo pipefail
HB=$(cd "$(dirname "$0")" && pwd)
DATA=$(cd "$HB/../data" && pwd)
CIRCL=$(cd "$HB/../../06-circl/circl" && pwd)
export PATH=$PATH:/usr/local/go/bin
D=$(date +%m%d)
PL1=${PL1:-45}; NODE=${NODE:-c220g5}
STEPS=${STEPS:-"leak cost mask"}
commit() { (cd "$DATA" && git add "$1" && git commit -q -m "$NODE class1: $(basename "$1")" -- "$1" && echo "committed $1") || echo "commit of $1 failed"; }
step() { echo "=== $(date -Is) START $1"; }
meta() { { hostname; date -Is; uname -a; grep -m1 microcode /proc/cpuinfo; "$HB/hbctl.sh" status; lscpu; } > "$1/meta.txt" 2>&1; }

for s in $STEPS; do
  case $s in
  leak)
    step leak; o=$DATA/matrix-$NODE-class1-$D
    RAPL="$PL1 $PL1" OUT=$o ROUNDS=10 DEFENSES="none blind projrand validate" bash "$HB/final_matrix.sh"; commit "$o" ;;
  cost)
    step cost; o=$DATA/cost-$NODE-class1-$D
    OUT=$o ROUNDS=10 ARMS="none blind projrand validate" bash "$HB/cost_eval.sh"; commit "$o" ;;
  mask)   # stock RAPL, quiet node; 10 repetitions of every benchmark
    step mask; o=$DATA/masking-$NODE-$D; mkdir -p "$o"; meta "$o"
    "$HB/hbctl.sh" quiet >/dev/null; "$HB/hbctl.sh" rapl-restore >/dev/null
    (cd "$CIRCL" && go test -vet=off -count=1 -run 'Masked|ProjRand' -v ./dh/sidh/internal/p751/ > "$o/tests.txt" 2>&1
     go test -vet=off -count=1 -tags hbcount -run OpCounts -v ./dh/sidh/internal/p751/ > "$o/opcount.txt" 2>&1
     go test -vet=off -count=10 -run XXX -bench 'Masking|DecapsParts|LadderDefenses' ./dh/sidh/internal/p751/ > "$o/bench.txt" 2>&1)
    "$CIRCL/../../venv/bin/python" "$HB/../analysis/masking_estimate.py" "$o" | tee "$o/estimate.txt"
    commit "$o" ;;
  esac
done
echo "=== $(date -Is) ALL_CLASS1_DONE"
