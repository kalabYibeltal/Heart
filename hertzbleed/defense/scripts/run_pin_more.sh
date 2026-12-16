#!/usr/bin/env bash
# More rounds for pin_18 (1.8 GHz) and pin_min until K99 lower bound > 300 (stopped by pin_more_check.py).
export PATH=$PATH:/usr/local/go/bin
cd /users/kalab/Heart/hertzbleed/defense/scripts
RAPL="35 35" OUT=/users/kalab/Heart/hertzbleed/defense/data/matrix-c220g1-pinmore-1216 ROUNDS=40 DEFENSES="none pin_18 pin_min" bash final_matrix.sh
