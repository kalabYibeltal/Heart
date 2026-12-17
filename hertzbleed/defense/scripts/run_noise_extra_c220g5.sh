#!/usr/bin/env bash
# Extra Class 4 noise points (40–90 ms) for Fig 5, c220g5, 45 W/pkg, 10 rounds, own none.
# c220g5 counterpart of run_noise_extra.sh (c220g1, 35 W/pkg); fills the c220g5 grid to match c220g1.
#   tmux new -d -s noise5 'bash ~/Heart/hertzbleed/defense/scripts/run_noise_extra_c220g5.sh 2>&1 | tee ~/noise5.log'
export PATH=$PATH:/usr/local/go/bin
DATA=/users/kalab/Heart/hertzbleed/defense/data
O=$DATA/matrix-c220g5-noise-$(date +%m%d)
cd /users/kalab/Heart/hertzbleed/defense/scripts
RAPL="45 45" OUT=$O ROUNDS=10 DEFENSES="none noise_40000 noise_50000 noise_60000 noise_70000 noise_80000 noise_90000" bash final_matrix.sh
cd $DATA && git add "$O" && git commit -q -m "c220g5 noise sweep 40-90 ms: $(basename $O)" -- "$O" && echo "committed $O"
echo ALL_NOISE_DONE
