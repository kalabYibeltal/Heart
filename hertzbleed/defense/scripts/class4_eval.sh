#!/usr/bin/env bash
# c220g5 Class 4 noise-injection sweep at the leaking RAPL point (45 W/package).
# noise_U = busy-spin U[0, U µs] after every top-level ladder (~2 ladders per decaps,
# ~600 per ALL_DURATION sample = 300 decaps over 40 CPUs, so ~15 draws per CPU per sample).
# Run in tmux:  tmux new -d -s c4 'bash ~/Heart/hertzbleed/defense/scripts/class4_eval.sh'
HB=~/Heart/hertzbleed/defense/scripts
# RAPL="W0 W1" sets a per-package PL1 (calibrate with rapl_pkg_calib.sh; node 328672 needs "52 45").
$HB/hbctl.sh quiet
if [[ -n ${RAPL:-} ]]; then $HB/hbctl.sh rapl-set-pkg $RAPL; else $HB/hbctl.sh rapl-set 45; fi
trap '$HB/hbctl.sh rapl-restore' EXIT
OUT=${OUT:-~/Heart/hertzbleed/defense/data/matrix-c220g5-noise-$(date +%m%d-%H%M)} ROUNDS=${ROUNDS:-6} POWERLOG=1 \
  DEFENSES=${DEFENSES:-"none noise_1000 noise_10000 noise_30000 noise_100000"} $HB/run_defense_matrix.sh
