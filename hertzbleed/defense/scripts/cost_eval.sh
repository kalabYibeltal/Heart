#!/usr/bin/env bash
# cost_eval.sh — end-to-end single-request cost of every defense on an HONEST SIKEp751
# Decapsulate, stock RAPL (no cap), round-robin: ROUNDS × (every arm, BENCH decaps each).
#   ARMS="none chunk14 pin_17 turbo_off" ROUNDS=10 bash cost_eval.sh
# Output: data/cost-<host>-<date>/{meta.txt,raw.txt,summary.txt}; raw = "arm round ns_per_op".
# Arms use the same names as run_defense_matrix.sh (pin_R, prand_A_B, noise_U, pipeline14xW, ...).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
CIRCL=$ROOT/06-circl/circl
PY=$ROOT/venv/bin/python; [[ -x $PY ]] || PY=python3
export PATH=$PATH:/usr/local/go/bin
ROUNDS=${ROUNDS:-10}; BENCH=${BENCH:-100}
ARMS=${ARMS:-"none chunk14 validate blind noise_1000 noise_100000 turbo_off pin_min"}
OUT=${OUT:-$ROOT/defense/data/cost-$(hostname -s)-$(date +%m%d-%H%M)}
mkdir -p "$OUT"
TB=$OUT/decaps.test
( cd "$CIRCL" && go test -c -vet=off -o "$TB" ./dh/sidh/ )
BACKEND=msr; (( 0x$(sudo rdmsr -p0 0x770 2>/dev/null || echo 0) & 1 )) && BACKEND=hwp

env_of() {
  local a=$1
  case $a in
    none|turbo_off|pin_min) echo "" ;;
    chunk14) echo "HB_STAGES=14" ;;
    blind) echo "HB_BLIND=1" ;;
    projrand) echo "HB_PROJRAND=1" ;;
    validate) echo "HB_VALIDATE=1" ;;
    noise_*) echo "HB_NOISE_NS=$(( ${a#noise_} * 1000 ))" ;;
    pipeline14x*) local w=${a#pipeline14x}; echo "HB_STAGES=14 HB_WORKERS=$w HB_WORKER_CPUS=0-$((w-1))" ;;
    pin_*) echo "HB_STAGES=14 HB_PSTATE_RAND=1 HB_PSTATE_BACKEND=$BACKEND HB_PSTATE_RATIOS=${a#pin_}" ;;
    prand_*) local r=${a#prand_}
      echo "HB_STAGES=14 HB_PSTATE_RAND=1 HB_PSTATE_BACKEND=$BACKEND HB_PSTATE_RATIOS=$(seq -s, ${r%_*} ${r#*_})" ;;
    *) echo "unknown arm $a" >&2; exit 1 ;;
  esac
}
is_pstate() { [[ $1 =~ ^pin_[0-9]+$ || $1 == prand_* ]]; }
set_mode() {
  [[ $BACKEND == msr ]] || return 0
  [[ $(cat /sys/devices/system/cpu/intel_pstate/status) == "$1" ]] || "$HERE/hbctl.sh" pstate-$1 >/dev/null
}
lo_of() { local r=${1#pin_}; r=${r#prand_}; echo "${r%%_*}"; }
for a in $ARMS; do env_of "$a" >/dev/null; done   # validate names before starting

{ echo "host=$(hostname) date=$(date -Is) rounds=$ROUNDS bench=$BENCH backend=$BACKEND arms=$ARMS"
  "$HERE/hbctl.sh" status; uname -a; grep -m1 microcode /proc/cpuinfo; lscpu; } > "$OUT/meta.txt" 2>&1
trap '"$HERE/hbctl.sh" turbo on >/dev/null; "$HERE/hbctl.sh" unpin >/dev/null; set_mode active; [[ $BACKEND == hwp ]] && "$HERE/hbctl.sh" hwp-reset >/dev/null || true' EXIT
"$HERE/hbctl.sh" quiet >/dev/null

for r in $(seq 1 "$ROUNDS"); do
  for a in $ARMS; do
    if is_pstate "$a"; then set_mode passive; [[ $BACKEND == msr ]] && "$HERE/hbctl.sh" perfctl "$(lo_of "$a")" >/dev/null
    else set_mode active; fi
    [[ $a == turbo_off ]] && "$HERE/hbctl.sh" turbo off >/dev/null
    [[ $a == pin_min ]] && "$HERE/hbctl.sh" pin-min >/dev/null
    pre=""; is_pstate "$a" && pre="sudo"
    ns=$(cd "$CIRCL/dh/sidh" && $pre env $(env_of "$a") "$TB" -test.run XXX -test.bench DecapsEnv \
           -test.benchtime "${BENCH}x" -test.count 1 | awk '/^BenchmarkDecapsEnv/ {print $3}')
    [[ $a == turbo_off ]] && "$HERE/hbctl.sh" turbo on >/dev/null
    [[ $a == pin_min ]] && "$HERE/hbctl.sh" unpin >/dev/null
    [[ $BACKEND == hwp ]] && is_pstate "$a" && "$HERE/hbctl.sh" hwp-reset >/dev/null
    echo "$a $r $ns" | tee -a "$OUT/raw.txt"
  done
done
$PY "$ROOT/defense/analysis/cost_stats.py" "$OUT/raw.txt" | tee "$OUT/summary.txt"
rm -f "$TB"
