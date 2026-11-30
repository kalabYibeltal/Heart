#!/usr/bin/env bash
# Per-package RAPL calibration: find a PL1 for each package so both run at a similar
# busy MHz under the attack load (packages of the same SKU can differ a lot in power draw).
#   P1W=45 P0WS="50 55 60 65" bash rapl_pkg_calib.sh
# Prints per-package Busy MHz / PkgWatt (turbostat rows with Busy%>50) per setting.
HB=$(cd "$(dirname "$0")" && pwd)
BIN=$HB/../../06-circl/circl/dh/sidh/POC_ATTACK/sike_local
P1W=${P1W:-45}; P0WS=${P0WS:-"45 50 55 60 65"}; ITERS=${ITERS:-30}
OUT=${OUT:-$HB/../data/rapl-pkg-calib-$(hostname -s)-$(date +%m%d-%H%M)}; mkdir -p "$OUT"
trap '$HB/hbctl.sh rapl-restore >/dev/null' EXIT
$HB/hbctl.sh quiet >/dev/null
for w0 in $P0WS; do
  $HB/hbctl.sh rapl-set-pkg "$w0" "$P1W" >/dev/null
  sudo turbostat -q -s Package,Busy%,Bzy_MHz,PkgWatt -i 2 > "$OUT/p0_${w0}.txt" 2>&1 & ts=$!
  "$BIN" 0 1 2 300 "$ITERS" | grep '^ALL_DURATION' > "$OUT/p0_${w0}_dur.txt"
  sudo pkill -f "turbostat -q -s Package"; wait $ts 2>/dev/null
  awk -v w0="$w0" 'NF==4 && $2+0>50 && $1!="-" {n[$1]++; b[$1]+=$3; w[$1]+=$4}
    END{printf "pkg0=%sW:", w0; for(p in n) printf "  pkg%s %.0f MHz %.1f W", p, b[p]/n[p], w[p]/n[p]; print ""}' "$OUT/p0_${w0}.txt"
done | tee "$OUT/summary.txt"
