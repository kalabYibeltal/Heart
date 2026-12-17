#!/usr/bin/env bash
# run_defense_matrix.sh — timing-variant local POC under each defense config.
#
# For every defense in DEFENSES and every round, runs sike_local with flip=0
# and flip=1 (alternating, to cancel slow drift) and appends the per-iteration
# ALL_DURATION lines to $OUT/<defense>_f<flip>.txt. Then runs
# averaging_curve.py on each pair.
#
#   ./run_defense_matrix.sh                 # all defenses, defaults below
#   DEFENSES="none noise50us" ROUNDS=5 ./run_defense_matrix.sh
#   DRY=1 ./run_defense_matrix.sh           # print commands only
#   DEFENSES="prand_8_30 prand_22_30" ...   # random P-state over ratios A..B
#   DEFENSES="noise_1000 noise_20000" ...   # Class 4 noise U[0, N µs] per ladder
#   POWERLOG=1 ...                          # turbostat Busy%/MHz/PkgWatt per defense -> <d>_power.txt
#   ROUNDROBIN=1 ...                        # outer loop = rounds, inner = configs (spreads drift
#                                           # evenly over configs; use for every final run)
#   DEFENSES="pin_17 turbo_off pin_min" ... # pin_R = prand_R_R; turbo_off / pin_min set the
#                                           # system knob (hbctl.sh) around each run
# On non-HWP nodes (msr backend, e.g. c220g1) prand_/pin_ runs switch intel_pstate to passive +
# userspace and preset PERF_CTL on all CPUs; every other config runs in active/powersave.
#
# Pre-req (see CLAUDE.md "Experiment protocol"): idle node, hbctl.sh quiet,
# RAPL set so the CPU throttles, warm-up. pstate_* defenses additionally need
# hbctl.sh pstate-check == HONORED (NOT the case on HPE m510).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
BIN=$ROOT/06-circl/circl/dh/sidh/POC_ATTACK/sike_local
AVG=$ROOT/defense/analysis/averaging_curve.py
PY=$ROOT/venv/bin/python; [[ -x $PY ]] || PY=python3

KEY=${KEY:-1}; BIT=${BIT:-2}; THREADS=${THREADS:-300}; ITERS=${ITERS:-100}; ROUNDS=${ROUNDS:-10}
OUT=${OUT:-$ROOT/defense/data/matrix-$(hostname -s)-$(date +%m%d-%H%M)}
NCPU=$(nproc)
# P-state backend: hwp on HWP-enabled CPUs (IA32_PM_ENABLE=1, e.g. c220g5), else msr.
if [[ -z ${PSTATE_BACKEND:-} ]]; then
  PSTATE_BACKEND=msr
  (( 0x$(sudo rdmsr -p0 0x770 2>/dev/null || echo 0) & 1 )) && PSTATE_BACKEND=hwp
fi

declare -A ENVS=(
  [none]=""
  [chunk14]="HB_STAGES=14"
  [pipeline14]="HB_STAGES=14 HB_WORKERS=$NCPU"
  [pipeline27]="HB_STAGES=27 HB_WORKERS=$NCPU"
  [pstate_rand14]="HB_STAGES=14 HB_WORKERS=$NCPU HB_PSTATE_RAND=1 HB_PSTATE_BACKEND=$PSTATE_BACKEND"
  [pstate_rand14_nw]="HB_STAGES=14 HB_PSTATE_RAND=1 HB_PSTATE_BACKEND=$PSTATE_BACKEND"
  # ratios capped so the package stays under a lowered RAPL PL1 (forced P is only a ceiling)
  [pstate_rand14_lo]="HB_STAGES=14 HB_PSTATE_RAND=1 HB_PSTATE_BACKEND=$PSTATE_BACKEND HB_PSTATE_RATIOS=${LO_RATIOS:-8,9,10,11,12,13,14,15,16}"
  [noise50us]="HB_NOISE_NS=50000"
  [noise1ms]="HB_NOISE_NS=1000000"
  [blind]="HB_BLIND=1"
  [projrand]="HB_PROJRAND=1"   # randomized projective coordinates (Class 1, expected to FAIL)
  [validate]="HB_VALIDATE=1"   # CIRCL 10923e8 CLN validation in DeriveSecretB (Class 1)
  # Goldilocks-style online scheduler (defense/tools/gl_sched.c; the daemon IS the defense, library
  # path = none). gl_warm: daemon started at the config's slot + GL_WARM_S s unmeasured attack load,
  # then both flips with the daemon running. gl_cold: daemon restarted from ratio 32 before EVERY batch.
  [gl_warm]=""
  [gl_cold]=""
)
GL=$ROOT/defense/tools/gl_sched
GL_WARM_S=${GL_WARM_S:-60}
DEFENSES=${DEFENSES:-"none chunk14 pipeline14 pipeline27 noise50us noise1ms blind"}

[[ -x $BIN ]] || { echo "build sike_local first (see CLAUDE.md)"; exit 1; }
mkdir -p "$OUT"
{ echo "host=$(hostname) date=$(date -Is) key=$KEY bit=$BIT threads=$THREADS iters=$ITERS rounds=$ROUNDS pstate_backend=$PSTATE_BACKEND roundrobin=${ROUNDROBIN:-0}"
  echo "defenses=$DEFENSES"
  "$HERE/hbctl.sh" status 2>/dev/null || true
  echo "--- uname"; uname -a
  echo "--- microcode"; grep -m1 microcode /proc/cpuinfo
  echo "--- lscpu"; lscpu; } > "$OUT/meta.txt"

# ---- per-config environment + system knobs ----
for d in $DEFENSES; do
  # prand_A_B = random P-state per chunk (14 chunks, no worker pool), ratios A..B
  if [[ $d =~ ^prand_([0-9]+)_([0-9]+)$ ]]; then
    ENVS[$d]="HB_STAGES=14 HB_PSTATE_RAND=1 HB_PSTATE_BACKEND=$PSTATE_BACKEND HB_PSTATE_RATIOS=$(seq -s, ${BASH_REMATCH[1]} ${BASH_REMATCH[2]})"
  fi
  # pin_R = fixed ratio R, same code path / write rate as prand (= prand_R_R)
  if [[ $d =~ ^pin_([0-9]+)$ ]]; then
    ENVS[$d]="HB_STAGES=14 HB_PSTATE_RAND=1 HB_PSTATE_BACKEND=$PSTATE_BACKEND HB_PSTATE_RATIOS=${BASH_REMATCH[1]}"
  fi
  # noise_U = busy-spin U[0, U µs] after every top-level ladder (Class 4)
  if [[ $d =~ ^noise_([0-9]+)$ ]]; then
    ENVS[$d]="HB_NOISE_NS=$(( BASH_REMATCH[1] * 1000 ))"
  fi
  # system-knob defenses (Class 2 adopt): the knob is set by prep_cfg, no env
  [[ $d == turbo_off || $d == pin_min ]] && ENVS[$d]=""
  # pipeline14xW = 14-chunk pipeline over W workers (CPUs 0..W-1)
  if [[ $d =~ ^pipeline14x([0-9]+)$ ]]; then
    ENVS[$d]="HB_STAGES=14 HB_WORKERS=${BASH_REMATCH[1]} HB_WORKER_CPUS=0-$(( BASH_REMATCH[1] - 1 ))"
  fi
  [[ -v ENVS[$d] ]] || { echo "unknown defense $d"; exit 1; }
done

is_pstate() { [[ $1 == pstate_* || $1 == prand_* || $1 =~ ^pin_[0-9]+$ ]]; }
is_gl() { [[ $1 == gl_warm || $1 == gl_cold ]]; }
lo_ratio() {  # lowest ratio a P-state config will request
  if [[ $1 =~ ^prand_([0-9]+)_ || $1 =~ ^pin_([0-9]+)$ ]]; then echo "${BASH_REMATCH[1]}"
  else echo $(( (0x$(sudo rdmsr -p0 0xce) >> 40) & 0xff )); fi
}
set_mode() {  # non-HWP only: intel_pstate active|passive
  [[ $PSTATE_BACKEND == msr && -f /sys/devices/system/cpu/intel_pstate/status ]] || return 0
  [[ $(cat /sys/devices/system/cpu/intel_pstate/status) == "$1" ]] || "$HERE/hbctl.sh" pstate-$1 >/dev/null
}
prep_cfg() {
  [[ -n ${DRY:-} ]] && return 0
  if is_gl "$1"; then
    set_mode passive   # msr: the daemon writes PERF_CTL itself; active mode would overwrite it
    # hwp: the daemon writes HWP_REQUEST; dynamic boost would rewrite the first request (see hbctl hwp)
    [[ $PSTATE_BACKEND == hwp ]] && { echo 0 | sudo tee /sys/devices/system/cpu/intel_pstate/hwp_dynamic_boost >/dev/null; }
  elif is_pstate "$1"; then
    set_mode passive
    # preset every CPU (incl. idle SMT siblings) so no stale higher request lifts a core
    [[ $PSTATE_BACKEND == msr ]] && "$HERE/hbctl.sh" perfctl "$(lo_ratio "$1")" >/dev/null
  else
    set_mode active
  fi
  case $1 in
    turbo_off) "$HERE/hbctl.sh" turbo off >/dev/null ;;
    pin_min)   "$HERE/hbctl.sh" pin-min >/dev/null ;;
  esac
}
post_cfg() {
  [[ -n ${DRY:-} ]] && return 0
  case $1 in
    turbo_off) "$HERE/hbctl.sh" turbo on >/dev/null ;;
    pin_min)   "$HERE/hbctl.sh" unpin >/dev/null ;;
  esac
  { is_pstate "$1" || is_gl "$1"; } && [[ $PSTATE_BACKEND == hwp ]] && "$HERE/hbctl.sh" hwp-reset >/dev/null
  return 0
}
gl_stop() { [[ -f $OUT/.gl.pid ]] || return 0; sudo kill -TERM "$(cat "$OUT/.gl.pid")" 2>/dev/null || true
  while sudo kill -0 "$(cat "$OUT/.gl.pid")" 2>/dev/null; do sleep 0.2; done; rm -f "$OUT/.gl.pid"; }
trap 'gl_stop; post_cfg turbo_off; post_cfg pin_min; set_mode active; [[ $PSTATE_BACKEND == hwp && -z ${DRY:-} ]] && "$HERE/hbctl.sh" hwp-reset >/dev/null' EXIT

run_pair() {  # run_pair <defense> <round>: flip0 then flip1
  local d=$1 r=$2 tspid= cmd glenv=
  prep_cfg "$d"
  if is_gl "$d" && [[ -z ${DRY:-} ]]; then
    rm -f "$OUT/.gl.pid"
    sudo "$GL" -o "$OUT/gl_traj_${d}_r${r}.csv" -p "$OUT/.gl.pid" > "$OUT/gl_exit_${d}_r${r}.txt" &
    while [[ ! -s $OUT/.gl.pid ]]; do sleep 0.1; done
    if [[ $d == gl_warm ]]; then  # unmeasured convergence: attack load for GL_WARM_S s
      echo "[$(date +%H:%M:%S) $d r$r] warm-up ${GL_WARM_S}s"
      timeout "$GL_WARM_S" "$BIN" 0 "$KEY" "$BIT" "$THREADS" 100000 > /dev/null 2>&1 || true
    else
      glenv="HB_GL_RESET_PID=$(cat "$OUT/.gl.pid")"
    fi
  fi
  if [[ -n ${POWERLOG:-} && -z ${DRY:-} ]]; then
    echo "# round $r $(date -Is)" >> "$OUT/${d}_power.txt"
    sudo turbostat -q -s Package,Busy%,Bzy_MHz,PkgWatt -i ${POWER_INT:-5} >> "$OUT/${d}_power.txt" 2>&1 & tspid=$!
  fi
  for flip in 0 1; do
    cmd="env ${ENVS[$d]} $glenv $BIN $flip $KEY $BIT $THREADS $ITERS"
    { is_pstate "$d" || [[ $d == gl_cold ]]; } && cmd="sudo $cmd"
    echo "[$(date +%H:%M:%S) $d r$r f$flip] $cmd"
    [[ -n ${DRY:-} ]] && continue
    $cmd | tee -a "$OUT/${d}_f${flip}.log" | grep '^ALL_DURATION' >> "$OUT/${d}_f${flip}.txt"
  done
  [[ -n $tspid ]] && { sudo pkill -f "turbostat -q -s Package" || true; wait $tspid 2>/dev/null || true; }
  if is_gl "$d" && [[ -z ${DRY:-} ]]; then gl_stop; wait 2>/dev/null || true; gzip -f "$OUT/gl_traj_${d}_r${r}.csv"; fi
  post_cfg "$d"
}
summarize() {
  [[ -n ${DRY:-} ]] || $PY "$AVG" "$OUT/${1}_f0.txt" "$OUT/${1}_f1.txt" --label "$1" \
      --csv "$OUT/${1}_avg.csv" | tee "$OUT/${1}_avg.txt"
}

if [[ -n ${ROUNDROBIN:-} ]]; then
  for r in $(seq 1 "$ROUNDS"); do
    for d in $DEFENSES; do run_pair "$d" "$r"; done
    echo "[$(date +%H:%M:%S)] round $r/$ROUNDS done" | tee -a "$OUT/progress.txt"
  done
  for d in $DEFENSES; do summarize "$d"; done
else
  for d in $DEFENSES; do
    for r in $(seq 1 "$ROUNDS"); do run_pair "$d" "$r"; done
    summarize "$d"
  done
fi
[[ -n ${DRY:-} ]] || $PY "$ROOT/defense/analysis/round_stats.py" "$OUT" --iters "$ITERS" > "$OUT/round_stats.txt" 2>&1 || true
echo "results in $OUT"
