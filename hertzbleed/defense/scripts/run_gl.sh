#!/usr/bin/env bash
# Goldilocks-style scheduler evaluation (CLAUDE.md "GOLDILOCKS-STYLE ONLINE SCHEDULER"), c220g1, 35 W/pkg.
export PATH=$PATH:/usr/local/go/bin
cd /users/kalab/Heart/hertzbleed/defense/scripts
commit() { (cd /users/kalab/Heart/hertzbleed/defense/data && git add "$1" && git commit -q -m "c220g1 Goldilocks-style scheduler: $(basename "$1")" -- "$1" && echo "committed $1"); }
RAPL="35 35" OUT=/users/kalab/Heart/hertzbleed/defense/data/matrix-c220g1-gl-1216 ROUNDS=10 DEFENSES="none pin_19 gl_warm gl_cold" bash final_matrix.sh; commit /users/kalab/Heart/hertzbleed/defense/data/matrix-c220g1-gl-1216
ROUNDS=10 OUT=/users/kalab/Heart/hertzbleed/defense/data/cost-c220g1-gl-1216 bash gl_honest.sh; commit /users/kalab/Heart/hertzbleed/defense/data/cost-c220g1-gl-1216
echo ALL_GL_DONE
