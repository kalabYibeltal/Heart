#!/usr/bin/env bash
# gl_honest.sh — honest single-request cost of the Goldilocks-style scheduler (tools/gl_sched.c),
# same harness as cost_eval.sh (BenchmarkDecapsEnv, 1 thread, BENCH decaps per arm per round,
# default RAPL, round-robin). Arms:
#   none                    upstream path, intel_pstate active (reference)
#   pin_$PIN                same as cost_eval.sh pin_R (same-session reference; PIN=19 c220g1, 18 c220g5)
#   gl_honest_cold          daemon started fresh (1-core max turbo ratio) at the default power limit, then the bench
#   gl_honest_after_attack  daemon started, PL1 35 W/pkg + GL_WARM_S s attack load (= gl_warm state),
#                           PL1 restored, then the bench with the daemon still running (no revisits)
#   ROUNDS=10 OUT=... [PL1=35 PIN=19] bash gl_honest.sh   (backend msr/hwp auto-detected, as in the matrix)
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
CIRCL=$ROOT/06-circl/circl
BIN=$CIRCL/dh/sidh/POC_ATTACK/sike_local
GL=$ROOT/defense/tools/gl_sched
PY=$ROOT/venv/bin/python; [[ -x $PY ]] || PY=python3
export PATH=$PATH:/usr/local/go/bin
ROUNDS=${ROUNDS:-10}; BENCH=${BENCH:-100}; GL_WARM_S=${GL_WARM_S:-60}; PL1=${PL1:-35}
PIN=${PIN:-19}
ARMS=${ARMS:-"none pin_$PIN gl_honest_cold gl_honest_after_attack"}
BACKEND=msr; (( 0x$(sudo rdmsr -p0 0x770 2>/dev/null || echo 0) & 1 )) && BACKEND=hwp
OUT=${OUT:?}
mkdir -p "$OUT"
TB=$OUT/decaps.test
( cd "$CIRCL" && go test -c -vet=off -o "$TB" ./dh/sidh/ )

set_mode() { [[ $BACKEND == msr ]] || return 0; [[ $(cat /sys/devices/system/cpu/intel_pstate/status) == "$1" ]] || "$HERE/hbctl.sh" pstate-$1 >/dev/null; }
hwp_reset() { [[ $BACKEND == hwp ]] && "$HERE/hbctl.sh" hwp-reset >/dev/null; return 0; }
gl_start() { rm -f "$OUT/.gl.pid"
  [[ $BACKEND == hwp ]] && { echo 0 | sudo tee /sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost >/dev/null; }
  sudo "$GL" -o "$1" -p "$OUT/.gl.pid" > "$2" &
  while [[ ! -s $OUT/.gl.pid ]]; do sleep 0.1; done; }
gl_stop() { [[ -f $OUT/.gl.pid ]] || return 0; sudo kill -TERM "$(cat "$OUT/.gl.pid")" 2>/dev/null || true
  while sudo kill -0 "$(cat "$OUT/.gl.pid")" 2>/dev/null; do sleep 0.2; done; rm -f "$OUT/.gl.pid"; wait 2>/dev/null || true; }
bench() { (cd "$CIRCL/dh/sidh" && $1 env $2 "$TB" -test.run XXX -test.bench DecapsEnv \
           -test.benchtime "${BENCH}x" -test.count 1 | awk '/^BenchmarkDecapsEnv/ {print $3}'); }

{ echo "host=$(hostname) date=$(date -Is) backend=$BACKEND pin=$PIN rounds=$ROUNDS bench=$BENCH warm=$GL_WARM_S pl1_attack=$PL1 arms=$ARMS"
  "$HERE/hbctl.sh" status; uname -a; grep -m1 microcode /proc/cpuinfo; lscpu; } > "$OUT/meta.txt" 2>&1
trap 'gl_stop; "$HERE/hbctl.sh" rapl-restore >/dev/null 2>&1 || true; set_mode active; hwp_reset' EXIT
"$HERE/hbctl.sh" quiet >/dev/null

for r in $(seq 1 "$ROUNDS"); do
  for a in $ARMS; do
    case $a in
      none) set_mode active; ns=$(bench "" "") ;;
      pin_$PIN) set_mode passive
        if [[ $BACKEND == msr ]]; then "$HERE/hbctl.sh" perfctl "$PIN" >/dev/null; else "$HERE/hbctl.sh" hwp "$PIN" >/dev/null; fi
        ns=$(bench sudo "HB_STAGES=14 HB_PSTATE_RAND=1 HB_PSTATE_BACKEND=$BACKEND HB_PSTATE_RATIOS=$PIN"); hwp_reset ;;
      gl_honest_cold) set_mode passive
        gl_start "$OUT/gl_traj_${a}_r$r.csv" "$OUT/gl_exit_${a}_r$r.txt"
        ns=$(bench "" ""); gl_stop; hwp_reset ;;
      gl_honest_after_attack) set_mode passive
        gl_start "$OUT/gl_traj_${a}_r$r.csv" "$OUT/gl_exit_${a}_r$r.txt"
        "$HERE/hbctl.sh" rapl-set-pkg "$PL1" "$PL1" >/dev/null
        timeout "$GL_WARM_S" "$BIN" 0 1 2 300 100000 > /dev/null 2>&1 || true
        "$HERE/hbctl.sh" rapl-restore >/dev/null
        sleep 2   # let the 1 s RAPL window refill at the default limit
        ns=$(bench "" ""); gl_stop; hwp_reset ;;
      *) echo "unknown arm $a"; exit 1 ;;
    esac
    [[ -f $OUT/gl_traj_${a}_r$r.csv ]] && gzip -f "$OUT/gl_traj_${a}_r$r.csv"
    echo "$a $r $ns" | tee -a "$OUT/raw.txt"
  done
done
$PY "$ROOT/defense/analysis/cost_stats.py" "$OUT/raw.txt" | tee "$OUT/summary.txt"
for f in "$OUT"/gl_exit_*.txt; do echo "$(basename "$f" .txt) $(cat "$f")"; done > "$OUT/gl_final_ratios.txt"
rm -f "$TB"
echo GL_HONEST_DONE
