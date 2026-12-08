#!/usr/bin/env bash
# Per-package RAPL calibration: find a PL1 for each package so both run at a similar
# busy MHz under the attack load (packages of the same SKU can differ a lot in power draw).
#   P1W=45 P0WS="50 55 60 65" bash rapl_pkg_calib.sh
#   P1W=same P0WS="85 75 65 55 45" bash rapl_pkg_calib.sh   # both packages at the same PL1
# Prints per-package Busy MHz / PkgWatt (turbostat rows with Busy%>50) per setting.
HB=$(cd "$(dirname "$0")" && pwd)
PY=$HB/../../venv/bin/python; [[ -x $PY ]] || PY=python3
BIN=$HB/../../06-circl/circl/dh/sidh/POC_ATTACK/sike_local
P1W=${P1W:-45}; P0WS=${P0WS:-"45 50 55 60 65"}; ITERS=${ITERS:-30}
OUT=${OUT:-$HB/../data/rapl-pkg-calib-$(hostname -s)-$(date +%m%d-%H%M)}; mkdir -p "$OUT"
trap '$HB/hbctl.sh rapl-restore >/dev/null' EXIT
$HB/hbctl.sh quiet >/dev/null
{ hostname; date -Is; uname -a; grep -m1 microcode /proc/cpuinfo; $HB/hbctl.sh status; echo "P0WS=$P0WS P1W=$P1W ITERS=$ITERS"; } > "$OUT/meta.txt" 2>&1
for w0 in $P0WS; do
  w1=$P1W; [[ $w1 == same ]] && w1=$w0
  $HB/hbctl.sh rapl-set-pkg "$w0" "$w1" >/dev/null
  sudo turbostat -q -s Package,Busy%,Bzy_MHz,PkgWatt -i 2 > "$OUT/p0_${w0}.txt" 2>&1 & ts=$!
  "$BIN" 0 1 2 300 "$ITERS" | grep '^ALL_DURATION' > "$OUT/p0_${w0}_dur.txt"
  sudo pkill -f "turbostat -q -s Package"; wait $ts 2>/dev/null
  echo "pkg0=${w0}W pkg1=${w1}W: $("$PY" "$HB/../analysis/turbostat_parse.py" "$OUT/p0_${w0}.txt" | cut -d' ' -f2-)"
done | tee "$OUT/summary.txt"
