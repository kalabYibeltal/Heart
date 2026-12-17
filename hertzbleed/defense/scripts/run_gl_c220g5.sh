#!/usr/bin/env bash
# Goldilocks-style scheduler evaluation on c220g5 (counterpart of run_gl.sh, c220g1 35 W/pkg).
# 45 W/pkg (the c220g5 operating point), HWP backend (gl_sched auto-detects; start 30, floor 8, base 2200),
# reference pin = 1.8 GHz (highest pin that held on c220g5, matrix-c220g5-final-1-1209).
#   tmux new -d -s gl5 'bash ~/Heart/hertzbleed/defense/scripts/run_gl_c220g5.sh 2>&1 | tee ~/gl5.log'
export PATH=$PATH:/usr/local/go/bin
DATA=/users/kalab/Heart/hertzbleed/defense/data
D=$(date +%m%d)
cd /users/kalab/Heart/hertzbleed/defense/scripts
commit() { (cd $DATA && git add "$1" && git commit -q -m "c220g5 Goldilocks-style scheduler: $(basename "$1")" -- "$1" && echo "committed $1"); }
make -C ../tools >/dev/null
M=$DATA/matrix-c220g5-gl-$D
RAPL="45 45" OUT=$M ROUNDS=10 DEFENSES="none pin_18 gl_warm gl_cold" bash final_matrix.sh; commit $M
C=$DATA/cost-c220g5-gl-$D
PL1=45 PIN=18 ROUNDS=10 OUT=$C bash gl_honest.sh; commit $C
/users/kalab/Heart/hertzbleed/venv/bin/python ../analysis/gl_summary.py $M $C > $M/gl_summary.txt 2>&1 && commit $M
echo ALL_GL5_DONE
