#!/usr/bin/env bash
# Repeat of gl_warm on c220g5 (45 W/pkg, 10 rounds, own none) to check whether the during-measurement
# ratchet seen in matrix-c220g5-gl-1216 is reproducible. Same design as run_gl_c220g5.sh.
export PATH=$PATH:/usr/local/go/bin
DATA=/users/kalab/Heart/hertzbleed/defense/data
M=$DATA/matrix-c220g5-glwarm-$(date +%m%d)
cd /users/kalab/Heart/hertzbleed/defense/scripts
RAPL="45 45" OUT=$M ROUNDS=10 DEFENSES="none gl_warm" bash final_matrix.sh
cd $DATA && git add "$M" && git commit -q -m "c220g5 gl_warm repeat: $(basename $M)" -- "$M" && echo "committed $M"
echo ALL_GLWARM_DONE
