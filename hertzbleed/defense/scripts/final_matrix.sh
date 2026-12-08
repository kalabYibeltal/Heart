#!/usr/bin/env bash
# final_matrix.sh — one ROUND-ROBIN defense matrix at a per-package RAPL setting (ISPASS final runs).
#   RAPL="35 35" DEFENSES="none pin_17 ..." ROUNDS=10 OUT=... bash final_matrix.sh
# Run inside tmux. Run NOTHING else on the node meanwhile. Restores RAPL/turbo/pstate on exit.
set -euo pipefail
HB=$(cd "$(dirname "$0")" && pwd)
: "${RAPL:?set RAPL=\"W0 W1\"}" "${DEFENSES:?}" "${OUT:?}"
mkdir -p "$OUT"
"$HB/hbctl.sh" quiet >/dev/null
"$HB/hbctl.sh" rapl-set-pkg $RAPL
trap '"$HB/hbctl.sh" rapl-restore >/dev/null' EXIT
echo "rapl_pl1_w=$RAPL" > "$OUT/rapl.txt"
ROUNDROBIN=1 POWERLOG=1 ROUNDS=${ROUNDS:-10} OUT=$OUT DEFENSES=$DEFENSES "$HB/run_defense_matrix.sh"
echo FINAL_MATRIX_DONE
