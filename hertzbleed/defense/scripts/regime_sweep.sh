#!/usr/bin/env bash
# regime_sweep.sh — Phase 1 operating regime: `none` at many PL1 values, ROUND-ROBIN
# (outer = rounds, inner = PL1 points; each point = flip0 then flip1 at that cap).
#   PL1S="85 52 49 46 43 40 37 34 31 28 25 22" ROUNDS=6 OUT=... bash regime_sweep.sh
# Output: <OUT>/W<pl1>_f{0,1}.txt (ALL_DURATION), W<pl1>_power.txt (turbostat), meta.txt,
#         round_stats.txt (round_stats.py over every W point, ref = highest PL1).
# Same PL1 on both packages (c220g1 packages match within ~50 MHz, see rapl-pkg-calib-c220g1-*).
set -euo pipefail
HB=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HB/../.." && pwd)
BIN=$ROOT/06-circl/circl/dh/sidh/POC_ATTACK/sike_local
PY=$ROOT/venv/bin/python; [[ -x $PY ]] || PY=python3
PL1S=${PL1S:-"85 52 49 46 43 40 37 34 31 28 25 22"}; ROUNDS=${ROUNDS:-6}
KEY=${KEY:-1}; BIT=${BIT:-2}; THREADS=${THREADS:-300}; ITERS=${ITERS:-100}
: "${OUT:?}"; mkdir -p "$OUT"
"$HB/hbctl.sh" quiet >/dev/null
[[ $(cat /sys/devices/system/cpu/intel_pstate/status) == active ]] || "$HB/hbctl.sh" pstate-active >/dev/null
{ echo "host=$(hostname) date=$(date -Is) key=$KEY bit=$BIT threads=$THREADS iters=$ITERS rounds=$ROUNDS pl1s=$PL1S roundrobin=1"
  "$HB/hbctl.sh" status; echo "--- uname"; uname -a; echo "--- microcode"; grep -m1 microcode /proc/cpuinfo
  echo "--- lscpu"; lscpu; } > "$OUT/meta.txt" 2>&1
trap '"$HB/hbctl.sh" rapl-restore >/dev/null' EXIT
for r in $(seq 1 "$ROUNDS"); do
  for w in $PL1S; do
    "$HB/hbctl.sh" rapl-set-pkg "$w" "$w" >/dev/null
    echo "# round $r $(date -Is)" >> "$OUT/W${w}_power.txt"
    sudo turbostat -q -s Package,Busy%,Bzy_MHz,PkgWatt -i 5 >> "$OUT/W${w}_power.txt" 2>&1 & ts=$!
    for flip in 0 1; do
      echo "[$(date +%H:%M:%S) W$w r$r f$flip]"
      "$BIN" $flip "$KEY" "$BIT" "$THREADS" "$ITERS" | tee -a "$OUT/W${w}_f${flip}.log" | grep '^ALL_DURATION' >> "$OUT/W${w}_f${flip}.txt"
    done
    sudo pkill -f "turbostat -q -s Package" || true; wait $ts 2>/dev/null || true
  done
  echo "[$(date +%H:%M:%S)] round $r/$ROUNDS done" | tee -a "$OUT/progress.txt"
done
ref=$(echo $PL1S | tr ' ' '\n' | sort -n | tail -1)
$PY "$ROOT/defense/analysis/round_stats.py" "$OUT" --iters "$ITERS" --ref "W$ref" > "$OUT/round_stats.txt" 2>&1 || true
for w in $PL1S; do echo "W$w $($PY "$ROOT/defense/analysis/turbostat_parse.py" "$OUT/W${w}_power.txt" | cut -d' ' -f2-)"; done > "$OUT/power_summary.txt"
echo REGIME_DONE
