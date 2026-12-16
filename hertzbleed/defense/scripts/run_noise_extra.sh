#!/usr/bin/env bash
# Extra Class 4 noise points (40–90 ms) for Fig 5, c220g1, 35 W/pkg, 10 rounds, own none.
export PATH=$PATH:/usr/local/go/bin
cd /users/kalab/Heart/hertzbleed/defense/scripts
RAPL="35 35" OUT=/users/kalab/Heart/hertzbleed/defense/data/matrix-c220g1-noise-1215 ROUNDS=10 DEFENSES="none noise_40000 noise_50000 noise_60000 noise_70000 noise_80000 noise_90000" bash final_matrix.sh
cd /users/kalab/Heart/hertzbleed/defense/data && git add "/users/kalab/Heart/hertzbleed/defense/data/matrix-c220g1-noise-1215" && git commit -q -m "c220g1 noise sweep 40-90 ms: $(basename /users/kalab/Heart/hertzbleed/defense/data/matrix-c220g1-noise-1215)" -- "/users/kalab/Heart/hertzbleed/defense/data/matrix-c220g1-noise-1215" && echo "committed /users/kalab/Heart/hertzbleed/defense/data/matrix-c220g1-noise-1215"
echo ALL_NOISE_DONE
