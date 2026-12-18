#!/usr/bin/env bash
# gl_warm on c220g5 with the FIXED busy rule in gl_sched (≥90% of the real interval, own core excluded).
# Same design as run_gl_c220g5.sh / run_glwarm_c220g5.sh: 45 W/pkg, 10 rounds, own none.
export PATH=$PATH:/usr/local/go/bin
DATA=/users/kalab/Heart/hertzbleed/defense/data
M=$DATA/matrix-c220g5-glfix-$(date +%m%d)
cd /users/kalab/Heart/hertzbleed/defense/scripts
make -C ../tools >/dev/null
RAPL="45 45" OUT=$M ROUNDS=10 DEFENSES="none gl_warm" bash final_matrix.sh
cd $DATA && git add "$M" && git commit -q -m "c220g5 gl_warm, fixed busy rule: $(basename $M)" -- "$M" && echo "committed $M"
echo ALL_GLFIX_DONE
