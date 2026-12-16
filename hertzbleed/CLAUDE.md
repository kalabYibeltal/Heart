# Hertzbleed Defense Characterization — Project Context
Following on the paper https://www.hertzbleed.com/hertzbleed.pdf

## Goal
Characterization + evaluation paper on the CLASS of defenses against
Hertzbleed (DVFS frequency side-channel, CVE-2022-24436). Target venues:
IISWC or ISPASS. Thesis: a four-axis characterization (performance,
security, developing effort, backward compatibility) of the defense space,
plus scoped formal results on why frequency-SCHEDULING defenses cannot
close the channel.

## Glossary (terms used in results below)
- ratio R = P-state = R × 100 MHz (8 = 0.8 GHz min, 22 = 2.2 GHz base, 30 = 3.0 GHz max turbo on c220g5).
- flip: 1st arg of sike_local. flip=0 = real key, flip=1 = target bit flipped. If flip0 and
  flip1 run times differ, the attacker learns the bit (= the leak). Defense goal: no difference.
- Cohen's d = (mean1−mean0)/pooled SD per measurement. K99 = measurements per bit for 99%
  correct guesses ≈ (4.65/d)². Baseline d=0.65 → K99≈51. Bigger K99 = better defense.
- epoch = interval between random P-state picks; currently 1 ladder chunk (HB_STAGES=14).
- worker pool (HB_WORKERS=N) = Class 3 pipeline: N threads pinned 1 per CPU, chunk k of a
  ladder runs on core (start+k) mod N.
- RAPL PL1 = package power cap (W, 1 s average). Lowering it is what makes the CPU throttle
  so Hertzbleed appears; a forced P-state above what the cap allows gets throttled anyway.

## What's already established (DO NOT re-derive, build on these)
- Baseline attack reproduced: local SIKE POC in CIRCL shows frequency
  separation between m_i==m_{i-1} (slower, lower freq) and m_i!=m_{i-1}
  (anomalous zero → less power → higher freq → faster).
- Hardware: tested on i5-8250U laptop (throttles naturally) and
  i7-10700K / Xeon E5-2640v4 (need RAPL power cap ~45W to force throttle).
- KEY PHYSICS FINDINGS (these drive the paper):
  1. Client CPUs share ONE voltage/frequency domain → no "quiet core"
     to hide low-power work on. Confirmed i5-8250U.
  2. DVFS reacts on ~1ms windows (running average), far coarser than a
     14-iteration ladder chunk (~22us) → sub-window scheduling is
     invisible to the channel.
  3. P-state transition latency ~20-70us > chunk runtime → per-chunk
     frequency randomization is physically too slow.
  4. Software P-state is a CEILING not a guarantee: high-power (normal)
     data gets throttled below a requested high P-state unless RAPL
     limit is raised. So forcing needs raised RAPL to actually hold.
  5. Any defense leaving the MEAN power/time secret-dependent is
     defeated by N-sample averaging (information-theoretic, à la
     Goldilocks).

## Defense taxonomy (5 classes, by which link in the chain they break)
chain: secret -> data-dependent power -> DVFS reaction -> freq change ->
       timing change -> observation
1. Make power secret-independent: masking, blinding, constant-weight,
   ciphertext validation (De Feo, deployed in CIRCL). ← root cause, works.
2. Make frequency secret-independent: disable turbo, Goldilocks (S&P'26,
   O(log t), ~2.75%), A-DVFS. Plus MY candidate: randomized forced-P-state
   scheduling (raise RAPL so it holds; random P per epoch; lower AVG
   latency than pinning).
3. Scheduling / work placement: pipeline core-interleave (I SHOWED FAILS),
   Gosched yield (I SHOWED WORSE), borrow-neighbor-entropy (fails under
   uniform attack), compensating dummy load (untested). RDVFS (2014,
   hardware analog, shown to fail). 
4. Reduce observation: restrict RAPL, rate-limit, noise injection
   (averageable/weak).
5. Key management: rotation/refresh (limits damage, doesn't close channel).

Further explanation 
## Class 3 — Scheduling / work placement (NO P-state control)
Split the 378-iteration Montgomery ladder into N chunks (N a divisor
of 378: 14/18/21/27), then pipeline/interleave chunks across cores,
letting hardware DVFS pick frequency normally. Goal: dilute any single
request's power contribution in the package aggregate.
Variants tried:
  - pipeline core-interleave → SHOWN FAILS (shared freq domain +
    ~1ms DVFS averaging)
  - Gosched cooperative yield → SHOWN WORSE (extends time in
    low-power state)
  - borrow-neighbor-entropy (resume chunk on a core whose freq was
    set by prior unrelated work) → fails under uniform attack traffic
    (all cores doing same secret-dependent work → correlated freqs)
  - compensating dummy high-power load in same ~1ms window → UNTESTED,
    could flatten package power, application-level
  - RDVFS (Avirneni/Somani 2014) = hardware analog, shown to fail due
    to one-to-one V-f mapping (= our shared-domain finding)
Core reason the pure-scheduling class cannot close the channel:
  you never change WHAT frequency the leaky work runs at — you only
  move it — and on a shared domain over a coarse window, moving it
  changes nothing the attacker observes.

## Class 2 addition — randomized FORCED P-state (my positive candidate)
This is SEPARATE from Class 3: here we explicitly SET frequency.
Split ladder into chunks/epochs; at each, set a RANDOM P-state
(requires raising RAPL limit so the forced P actually holds against
high-power data). Now time = Σ(const_cycles / my_random_f), which is
data-independent → closes the frequency channel like Goldilocks but
with lower AVERAGE latency via randomization vs pinning.
Open risks: transition latency bounds granularity; residual
power leaks (uncore/thermal/Thread Director); must verify the MEAN is
truly data-independent (else averageable).

## Class 1 — constant-weight coding (describe + cite, don't implement)
Encode data so every operand has fixed Hamming weight (e.g.
complementary/dual-rail: bit b → pair (b,¬b), so HW always = half the
bits). Makes the HW-component of power secret-independent.
Costs: 2x space, special HW-preserving arithmetic (brutal for SIKE
F_p² ops), breaks backward compat → high human effort.
IMPORTANT CAVEAT for our characterization: closes the Hamming-WEIGHT
channel but NOT the Hamming-DISTANCE (bit-transition) channel. Partial
defense. Good example of "which sub-channel does each defense actually
close" — a fine-grained axis reviewers will value.

## CHECKPOINT 2026-11-29 (end of session, node0.kalab-328672 expired) — RESUME HERE
Done this session (all results in the milestone log + "Class 1 validation — RESULTS LOG" at the end):
- Class 4 noise sweep DONE: weak defense; no effect up to +32% time, d 0.36→0.08 only at +81%
  (noise 100 ms/ladder), leak Δ unchanged → averageable.
- Class 1 CIRCL validation: priorities 1 (leak check: no leak, 30000/30000 rejected), 2 (cost
  +11.7%), 4a (toy enumeration p=71/107/431: 42.3M accepted inputs, zero zeros) DONE.
- New tools: `hbctl.sh rapl-set-pkg W0 W1`, `rapl_pkg_calib.sh`, `class4_eval.sh` (also used for
  Class 1 via DEFENSES=), `analysis/round_stats.py` (round-level CIs), `toy/toycln.c`.
NEXT (in order):
1. NEW NODE: per-package RAPL calibration first (`rapl_pkg_calib.sh`), then a fresh `none`.
   Run NOTHING else on the node during a matrix (contaminated a round this session).
2. Re-run `round_stats.py` on the old Class 2 matrices (cliffpin-1127, pinedge-1128, range-1124)
   — the per-sample SE 0.058 understated uncertainty; the "undetectable" bounds need redoing.
3. Class 1 item 4b (toy harness: flag F_p-subfield / low-HW structured values, not just zeros),
   4c (write the structural proof), 3 (fuzz DeriveSecretB, Sage differential), 5 (5fa296f cmov
   comparison: same leak+cost protocol).
4. Optional: more rounds for `validate` (6 rounds only bounds d < ~0.6); toy p=647 (e3=4) sampled.
5. Still open from before: Class 3 compensating dummy load; turbo-off adopt runs; DVFS τ bench.

## CloudLab quickstart (NEW NODE / NEW SESSION: START HERE)
Repo: github.com/kalabYibeltal/Heart (this file = Heart/hertzbleed/CLAUDE.md).
The patched CIRCL tree (1fc3638 + circl.patch + defense code) is committed
directly under 06-circl/circl/, so there is no need to clone or patch.
```sh
git clone https://github.com/kalabYibeltal/Heart.git ~/Heart
bash ~/Heart/hertzbleed/defense/setup-cloudlab.sh   # idempotent, ~3 min
```
setup-cloudlab.sh installs: apt `build-essential stress-ng msr-tools
cpufrequtils linux-tools-common linux-tools-$(uname -r) python3-venv`;
Go 1.21.13 to /usr/local/go (adds PATH to ~/.bashrc; Ubuntu 20.04's apt
golang is too old); `modprobe msr`; python venv at hertzbleed/venv from
defense/requirements.txt (numpy scipy matplotlib seaborn pandas). It then
builds 06-circl/local driver, sike_local/server/client, microbench, runs
the p751 tests, and runs `hbctl.sh pstate-check`.
Manual equivalents:
- `export PATH=$PATH:/usr/local/go/bin`
- Tests: `cd 06-circl/circl && go test -count=1 ./dh/sidh/internal/p751/`
  (the `dh/sidh` pkg itself needs `go test -vet=off`: the POC's Println calls fail Go 1.21 vet)
- POC: `cd 06-circl/circl/dh/sidh/POC_ATTACK && go build -o sike_local sike_local.go`
  (build ONE FILE at a time; the three POC mains share a package dir)
- Root + `sudo modprobe msr` are needed for MSR, RAPL sysfs, and P-state writes.
- To apply only the defense code onto a fresh upstream+circl.patch tree:
  `patch -p1 < ../defense.patch` (06-circl/defense.patch, regenerate with
  `git diff --relative=hertzbleed/06-circl/circl -- hertzbleed/06-circl/circl`).

## Code layout (defense project)
- `06-circl/circl/dh/sidh/internal/p751/defense.go`: ALL defense code.
  - `ScalarMul3Pt` is now a DISPATCHER; the untouched original is
    `scalarMul3PtRef` in curve.go (the oracle for tests). With no HB_* env
    set, behaviour is identical to upstream.
  - `LadderState`, `NewLadderState`, `ScalarMul3PtChunk(st,start,end)` (no
    final cswap), `FinishLadder` (final cswap, always in the CALLER),
    `ChunkBounds(nbits, stages)` (any stages works; 14/18/21/27 equal for 378).
  - Worker pool: per-worker queues, `runtime.LockOSThread` +
    `unix.SchedSetaffinity`; chunk k of request → worker (offset+k)%W
    (pipeline core-interleave). `StartWorkers(n)` wrapper kept.
  - Class 2 randomized forced P-state: random ratio (crypto/rand) before
    every chunk; backends `msr` (IA32_PERF_CTL 0x199) / `hwp` (IA32_HWP_REQUEST
    0x774 min=max, all SMT siblings; for HWP CPUs like c220g5) / `sysfs`
    (scaling_min/max) / `fake` (tests); default ratios = min..max non-turbo
    from MSR 0xCE; scope `cpu` or `all`.
  - Class 4 noise: busy-spin U[0, HB_NOISE_NS] after each top-level ladder.
  - Class 1 blinding: P'=P+[r]Q, m'=m−r mod ord(Q) (2^372 for A, 3^239
    for B), final ladder on x(P'), x(Q), x(P'−Q)=x(P+[r−1]Q); this costs 3 ladders.
    The big.Int scalar math is NOT constant-time (prototype).
  - `GetDefenseStats()` counters: ladders, chunks, P-state writes/errors.
- `.../p751/defense_test.go`: TestChunkedLadderMatchesOriginal (exact X/Z,
  stages 1..378, workers, P-state fake), TestBlindedLadderMatchesOriginal
  (projective eq, both sides), TestSharedSecretUnderDefenses (end-to-end
  SIDH ss), noise, chunk bounds, P-state write count. BenchmarkLadderDefenses.
- `POC_ATTACK/sike_local.go`, `sike_server.go`: call `GOMAXPROCS(NumCPU)` +
  `p751.ConfigureFromEnv()` at the top of main and print a `DEFENSE ...` line;
  sike_local prints `DEFENSE_STATS` at the end.
- `defense/scripts/hbctl.sh`: status | rapl-set W [W2] | rapl-raise |
  rapl-restore | turbo on|off | pin-min | unpin | pstate-passive |
  pstate-active | perfctl R | hwp R | hwp-reset | pstate-check (HWP-aware) | quiet.
  RAPL commands apply to every package (multi-socket).
- `defense/scripts/freqlog.py`: per-CPU scaling_cur_freq + pkg energy_uj every N ms → CSV.
- `defense/scripts/run_defense_matrix.sh`: sike_local flip 0/1 alternating per defense
  → `defense/data/matrix-<host>-<date>/` (COMMITTED: `!/defense/data/` in .gitignore,
  because nodes are ephemeral; ~0.5 MB per matrix) + averaging curves.
  Also there: `pstate-latency-c220g5-1124/`, `rapl-sweep-c220g5-1124/` (each has a README). `DRY=1` prints commands only.
- `defense/analysis/averaging_curve.py`: accuracy vs K (bootstrap + Gaussian
  Φ(d√K/2)), Welch t, K99, time-to-key; parses ALL_DURATION lines or numbers.
- `defense/microbench/pstate_latency.c`: P-state transition latency via
  constant-cycle loop + rdtsc after PERF_CTL write (needs HONORED node).

## Defense selection (env vars, read by sike_local / sike_server)
HB_STAGES=N  HB_WORKERS=W  HB_WORKER_CPUS=0-7,..  HB_PSTATE_RAND=1
HB_PSTATE_RATIOS=8,12,20  HB_PSTATE_BACKEND=msr|hwp|sysfs  HB_PSTATE_SCOPE=cpu|all
HB_NOISE_NS=50000  HB_BLIND=1   (can be combined; P-state needs sudo)
e.g. `HB_STAGES=14 HB_WORKERS=16 ./sike_local 0 1 2 300 100`

## CIRCL's deployed Hertzbleed patch = ciphertext validation (analysed 2026-11-25)
Upstream clone for reference: `~/circl-upstream` (github.com/cloudflare/circl, NOT in Heart).
- THE COMMIT: `10923e8` "sike mitigation of remote timing attack", 2022-06-03, author
  Yingchen Wang (USC, a Hertzbleed author). Our base `1fc3638` (2021-06-07) is BEFORE it, so
  06-circl/circl is unpatched (correct for the attack). Same change in p434/p503/p751 + templates.
  After 10923e8 upstream made only formatting and doc changes (SIDH is deprecated but still in the tree).
- In between: `5fa296f` (2021-10-10, armfazh, "Blinds the difference point…", bug reported
  by Hovav & Wang). This was the FIRST fix: inside the ladder, `cmov` a random point into R1
  whenever R1.X or R1.Z is zero (constant time). 10923e8 REMOVED that blinding and replaced it
  with validation. So CIRCL went from a constant-time in-ladder fix (Class 1, power) to an
  input-rejection fix (also Class 1, but it acts before the secret is touched). (c53fd24 = test-only.)
- WHERE: only `DeriveSecretB` (3-torsion side = SIKE decapsulator's STATIC key), before
  `ScalarMul3Pt`. DeriveSecretA (ephemeral side) is not validated. On failure, ss = crypto/rand
  bytes and it returns early. Decaps then fails the re-encryption compare and returns H(s‖ct)
  (implicit rejection), so the attacker gets no explicit error. Note that the REJECT path does NOT run
  the ladder/isogeny, so it is much faster than accept. That is fine because it depends only on the public ct.
- ALGORITHM = CLN test (Costello–Longa–Naehrig 2016), as suggested by De Feo et al., ePrint
  2022/054 "SIKE Channels". Input: ct/pk = x(P), x(Q), x(P−Q); curve A recovered from them.
  0. x(P−Q) ∉ {T=(0,0), O}  (X≠0 and Z≠0).
  1. e3 = floor((nbits+1)/log2 3) = 239 for p751 (nbits=378). Triple P and Q (e3−1) times
     (Pow3k, x-only). If either is O, it is not of full order. Reject.
  2. If [3^(e3−1)]P = ±[3^(e3−1)]Q (X_P·Z_Q − Z_P·X_Q = 0), P and Q are dependent. Reject.
  3. Triple once more: both must now be O (order exactly 3^e3). Otherwise reject.
  Pass ⇒ P,Q is a basis of E_A[3^e3] (CLN: then E_A is also supersingular).
  Data-dependent branches act only on PUBLIC input. e3 uses float math (fine).
- WHY IT KILLS HERTZBLEED: the attack ct (`Prep_ct` in our circl.patch) is built from
  P2+P3 (order 2^372·3^239) and T=(0,0) (order 2), i.e. points with 2-power components chosen
  so that the ladder hits the anomalous projective zero at the target bit. Those points cannot
  have order 3^239. VERIFIED on m510 (`cln_probe_test.go`): 5/5 honest Alice pks pass; 15/15
  attack cts (target bits 1,2,10,100,300) are rejected at CHECK 3 (order ≠ 3^e3).
  Characterization point: this does not make power constant. It makes the
  attacker-CONTROLLED secret-dependent zeros unreachable (it closes the amplifier, not the
  channel). Honest inputs still give normal HW/HD power variation, but without attacker control
  it is not amplified into a bit-distinguisher. It is also specific to the SIKE algorithm (high human
  effort, does not transfer to other primitives).
- COST (m510 D-1548, idle, powersave, Go bench 200×): CLN 3.9–4.5 ms vs DeriveSecretB 14.3 ms
  (≈+27–31% of that call); PublicKeyGenA (re-encryption) 14.7 ms ⇒ ≈ +13–15% of decaps
  (ESTIMATE from the parts, not an end-to-end decaps timing). The CIRCL/paper figure is ~5–11%. Next:
  measure end-to-end Decapsulate with vs. without validation, and run sike_local with validation
  in DeriveSecretB (expect d≈0: every attack ct is rejected).
- CLARIFICATIONS (Q&A 2026-11-25):
  * WHEN: the check runs ONCE, at the start of DeriveSecretB, on the input points (never inside the ladder).
    That is enough because every ladder register is aP+bQ; if P,Q is a basis of E[3^e3], every
    register has 3-power order, so it can never be T (order 2) or O at ANY step. The attacker
    PLANTS the zero via the choice of P,Q (Prep_ct solves for points that put T into R1/R2 at
    the target bit). A check at the zero itself would be a secret-dependent branch, which is why 5fa296f
    had to use a per-iteration constant-time cmov.
  * FALSE POSITIVES: none. An honest ct = 2^e2-isogeny image of the 3^e3 basis; the degree is
    coprime to 3, so the basis is kept. The check is deterministic. e3 via float is correct for all
    sets (137/159/239). Twist points: twist order (p−1)^2 has no factor of 3, so they are rejected.
  * FALSE NEGATIVES: none for the Hertzbleed zero (T/O). NOT ruled out: weaker power differences from
    valid-but-structured points (no zero persistence, no known attack) = the residual channel.
    Only the B side is checked; static-A raw SIDH users are unprotected.
  * OUTPUT on reject: ss = fresh random bytes, then re-encryption mismatch, then KEM returns H(s‖ct) =
    deterministic and identical to unpatched implicit rejection. There is no "correct" key for
    a crafted ct. NO TIME PADDING: reject skips the ~14 ms ladder+isogeny (≈18 vs ≈33 ms on m510,
    estimate), but rejection depends only on the public ct, so this leaks nothing about the key.
    Raw `sidh.DeriveSecret` callers get silent random bytes (different each call, no error).
  * 3^e3-TORSION: E[3^239] = {P : [3^239]P = O} ≅ (Z/3^239)^2 (a 2-D grid; a basis P,Q gives
    every point as aP+bQ; all orders are powers of 3). Alice's E[2^372] meets it only in O; T=(0,0)
    (order 2) lies in Alice's grid, NEVER in Bob's. Bob's kernel = P+[m]Q.
  * e3 FLOAT: floor((nbits+1)/log2 3) is exact in theory (value ∈ (e3, e3+0.63]). The margins
    above e3 are 0.54/0.63/0.12 (p434/p503/p751) ≫ 1e-13 double error ⇒ no rounding risk.
    It is a hard-codable constant (a style nit).
  * HONEST ct NEVER hits the zero: a valid basis ⇒ registers are [2^i]P or have coefficient ±1 on
    a basis element ⇒ never O; never T (wrong order). X=0 ⇔ T, Z=0 ⇔ O on a Montgomery curve.
    Only coincidental zero temporaries remain (~1/p ≈ 2^-751, which no attacker can steer).
- Probe: `06-circl/circl/dh/sidh/internal/p751/cln_probe_test.go` (TestCLNProbe,
  BenchmarkCLNVsLadder). Test-only; it does not change the decaps path.

## Correctness invariant
Every defense MUST produce the same result as the original ladder:
TestChunkedLadderMatchesOriginal (bit-identical R1.X/R1.Z) and
TestBlindedLadderMatchesOriginal / TestSharedSecretUnderDefenses
(projective / shared-secret equality). Keep them green; run with `-race` too.

## Measurement scripts that exist
- RAPL power cap to force throttling on high-TDP CPUs:
  `defense/scripts/hbctl.sh rapl-set 45` (saves the originals; `rapl-restore`).
- frequency logging: `defense/scripts/freqlog.py` (5 ms); also original
  06-circl/local driver (APERF/MPERF + PP0 energy every 1 ms).

## Node findings (CloudLab)
- **m510 (HPE ProLiant m510, Xeon D-1548 Broadwell-DE, 8C/16T, 2.0 GHz
  base, 2.6 GHz turbo, min 0.8 GHz, TDP/PL1 45 W, PL2 54 W, no HWP,
  intel_pstate active/powersave by default, Ubuntu 20.04, kernel 5.4).**
  FIRMWARE OWNS P-STATES: under load IA32_PERF_CTL is rewritten to ratio
  26 (max turbo). The kernel's msr:write_msr tracepoint shows no kernel
  writes, so the writer must be platform firmware (HPE Power Regulator via SMM).
  OS requests (PERF_CTL, scaling_setspeed, scaling_max_freq) are IGNORED.
  Only `no_turbo` is honored (busy core goes to 2.0 GHz). RAPL is presumably
  honored too (not yet verified).
  ⇒ m510 is OK for the baseline, Class 3, Class 4, Class 1 and turbo-off.
  It is NOT valid for Class 2 forced/randomized P-state, pin-min, or
  pstate_latency. Always run `hbctl.sh pstate-check` on a new node type.
  Candidate node types to try for Class 2: xl170 (E5-2640v4, same
  as the earlier server), c220g1/g2/d430 (Haswell E5-2630v3), c220g5
  (Skylake, HWP: boot with intel_pstate=no_hwp), c6525 (AMD, for the
  AMD generalization). Not yet verified.
- **c220g5 (2× Xeon Silver 4114 Skylake-SP, 10C/20T per socket, 40 CPUs,
  2.2 GHz base, 3.0 GHz max turbo, min 0.8 GHz, PL1 85 W / PL2 102 W PER
  PACKAGE, HWP ENABLED (IA32_PM_ENABLE=1 on all CPUs), intel_pstate
  active/powersave, kernel 5.4).** Verified 2026-11-24:
  - IA32_PERF_CTL is ignored (HWP owns P-states); passive mode refused (EBUSY,
    kernel 5.4 has no HWP+passive). NO REBOOT NEEDED: forcing works through
    IA32_HWP_REQUEST (0x774) with min=max=R, desired=0 → HONORED for R=8..30
    (busy core exactly R×100 MHz). Set intel_pstate/hwp_dynamic_boost=0 first
    (otherwise the first write got rewritten once).
  - SMT GOTCHA: the core resolves [max of siblings' mins, max of siblings'
    maxes], EVEN IF THE SIBLING IS IDLE. Writing only cpu4=8 with sibling cpu24
    at its default (8..30) → 2950 MHz. Both must be written. The `hwp` backend
    and pstate_latency now write all thread_siblings. (Paper point: an SMT
    co-tenant's HWP request raises your core's frequency ⇒ a cross-thread
    knob/leak; per-core forcing needs control of both hyperthreads.)
  - HWP TRANSITION LATENCY (pstate_latency, cpu4+24, 180 trials, pairs
    8↔22, 14↔22, 22→30, 30→8): ~UNIFORM over 30–550 µs (min 32, p25 172,
    median 338, p90 531, p99 770 µs) + ~13 µs halt during the switch.
    Interpretation: the PCU samples HWP requests on a ~500 µs tick. This is ~10×
    worse than finding 3's 20–70 µs (legacy PERF_CTL) ⇒ on HWP parts, per-chunk
    randomization is even more hopeless; epochs must be ≫0.5 ms (a whole ladder
    ≈ 3–4 ms is only ~6–8 epochs).
  - Default attack load (sike_local 300 thr) draws ~62 W/package at ~2.45 GHz
    (all-core turbo limit) → NOT power-limited → no leak at stock RAPL. Need
    `hbctl.sh rapl-set W` (now sets ALL packages). Setup phase of sike_local is
    ~10 s single-threaded before the ALL_DURATION loop (exclude from turbostat).
  - BASELINE RAPL SWEEP (sike_local 300 thr, key 1 bit 2, 3 alternating
    rounds × 40 iters × flip0/1, PL1 on both packages):
      60 W: 393.4 vs 391.0 ms (−0.6%, d=−0.32, p=0.014) marginal
      45 W: 516.1 vs 503.9 ms (−2.4%, d=−0.64, p=1e-6)  ← LEAKS, use this
      35 W: 781.6 vs 779.8 ms (−0.2%, p=0.55) gone (likely floored at 0.8 GHz)
    ⇒ the leak needs a power-limited regime that still has headroom above min
    frequency; too tight a cap kills the channel too (worth a figure).
  - CLASS 2 RANDOM-P MATRIX (2026-11-24, data/matrix-c220g5-class2-1124-2144,
    45 W/pkg, 6 rounds × 100 iters × flip0/1, N=599 each, epoch = 1 of 14 chunks):
      none            518.2 vs 510.0 ms  Δ=−1.59%  d=0.65  K99=51
      rand 8–16       839.8 vs 840.3 ms  Δ=+0.06%  d=0.04  (+62% time)
      rand 8–22 (nw)  694.5 vs 695.0 ms  Δ=+0.08%  d=0.04  (+34% time)
      rand 8–22 +pool 674.0 vs 674.2 ms  Δ=+0.04%  d=0.03  (+30% time)
    852,600 HWP writes, 0 errors per run. All three: leak NOT detectable
    (SE of d at N=599 ≈ 0.058, so d≈0.03–0.04 is noise; the script's K99 of
    11k–28k is an extrapolation of noise, NOT a measured residual leak).
    Honest bound: d < ~0.12 ⇒ K99 > ~1500 (≥30× more measurements than
    baseline). More data is needed to claim more.
    SURPRISE: 8–22 also held at 45 W (predicted throttling). Likely because
    the average ratio is 15 (~1.5 GHz), so 1 s-averaged package power stays
    under PL1.
    OPEN QUESTION FOR THE "randomized beats pinning" CLAIM: a FIXED ratio
    under the cap is also data-independent and may be faster than random
    8–22 (mean 1.5 GHz). Next: pin runs (`hbctl.sh hwp R`, R=8/15/18/22) at
    45 W, for security + time.
  - Use `hbctl.sh hwp R` / `hwp-reset`; HB_PSTATE_BACKEND=hwp leaves the forced
    ratio behind after exit, so always `hwp-reset` (run_defense_matrix does it).
- m510 ladder cost (idle box, powersave, Go bench, 378-bit B ladder):
  ref 3.65 ms, chunk14 3.73 ms (+2%), pipeline14×4 10.2 ms (2.8×, cross-
  core handoff), blind 8.8 ms (2.4×). One 27-iteration chunk ≈ 260 µs here.

## Milestones / status log (update as you go)
- [x] 2026-11-22 m510 node set up (Go 1.21.13, tools, venv); setup-cloudlab.sh written & verified.
- [x] 2026-11-22 Chunked ladder + pinned worker pool (Class 3) reconstructed; tests green.
- [x] 2026-11-22 Class 2 randomized forced-P-state implemented (msr/sysfs). Smoke-tested:
      392/392 MSR writes OK, but ineffective on m510 (firmware override, see above).
- [x] 2026-11-22 Class 4 noise injection implemented.
- [x] 2026-11-22 Class 1 blinding (P'=P+[r]Q) implemented; correct on both sides.
- [x] 2026-11-22 hbctl.sh, freqlog.py, run_defense_matrix.sh, averaging_curve.py,
      pstate_latency.c written (matrix NOT run yet; baseline deferred by request).
- [ ] BASELINE averaging curve (`DEFENSES=none run_defense_matrix.sh`), first with
      RAPL set so the D-1548 actually throttles (try `hbctl.sh rapl-set 25`).
      Verify the flip0/flip1 frequency separation exists on m510 first (06-circl/local driver).
- [ ] Run the matrix for chunk/pipeline/noise/blind on m510.
- [x] 2026-11-24 c220g5: pstate-check = HONORED via HWP_REQUEST (`hwp` backend added,
      SMT-sibling aware); pstate_latency measured (HWP: 30–550 µs uniform, median 338 µs).
- [x] 2026-11-24 c220g5 RAPL sweep: baseline leaks at 45 W/pkg (d=0.65, K99=51),
      not at 60 W (marginal) or 35 W (gone). 45 W = the Class 2 test condition.
- [x] 2026-11-24 c220g5 Class 2 random-P matrix at 45 W (ranges 0.8–1.6 and 0.8–2.2 GHz,
      ±worker pool): ALL closed the leak to below detection (d≈0.03–0.04 = noise), +30–62% time.
      SUCCESS for the candidate, with the pinning caveat (see c220g5 findings).
- [x] 2026-11-25 RANGE SWEEP RESULT (data/matrix-c220g5-range-1124-2346, 45 W, N=599/side,
      PStateErrors 0). Fresh baseline this session: d=0.48, K99=95 (yesterday 0.65/51 →
      session-to-session drift; always run `none` in the same session).
        config        f0 / f1 ms        Δ        d      slowdown vs none
        none          520.3 / 514.0   −1.21%   0.48   —
        prand_8_30    596.5 / 595.6   −0.15%   0.07   +15%   ← CLOSED (not significant)
        prand_15_30   527.5 / 521.9   −1.06%   0.56   +1%    leaks like baseline
        prand_18_30   524.4 / 517.0   −1.42%   0.71   +1%    leaks
        prand_22_30   521.5 / 515.2   −1.20%   0.51   0%     leaks
        prand_26_30   517.4 / 509.0   −1.64%   0.68   −1%    leaks
      Power: ~89.5 W for both packages (= the 45 W cap) in EVERY config. Busy freq ≈1.85 GHz
      for 15_30..26_30 and for none → the cap, not our request, sets the frequency whenever
      the requested ratio > ~18 (f_cap ≈ 1.85 GHz at 45 W). Those epochs are RAPL-throttled
      = data-dependent = Hertzbleed is back.
      ⇒ NO SMOOTH DIAL in this sweep: a CLIFF between min ratio 8 and 15. Physics model:
      epochs requesting f < f_cap are truly forced (safe); epochs requesting f > f_cap are
      throttled (leak). Leak should scale with the fraction of TIME spent throttled.
      prand_8_30 is the best point so far: undetectable at only +15% (vs +34% for 8_22,
      +62% for 8_16, both from the 1124-2144 run). Honest bound for 8_30: d < 0.07+2·0.058
      ≈ 0.18 ⇒ K99 ≳ 650 (≈7× baseline); d=0.07 may be a real small leak, so it needs
      more N to tell.
- [x] 2026-11-25 FIRST DIAL POINT FOUND (cliff dir, reviewed by Claude):
        none          518.0 / 510.9 ms  Δ=−1.37%  d=0.56  K99≈69
        prand_10_30   562.6 / 560.1 ms  Δ=−0.46%  d=0.24  K99≈363  slowdown +8.6%
      d=0.24 is ≈4 SE from 0, so this is a REAL partial leak: ~5× more measurements per bit
      than baseline, at +8.6% time. Together with 8_30 (undetectable, +15%) and 15_30 (full
      leak, +1%), this is the security/performance dial. Next: plot K99 vs slowdown;
      more N at 8_30 and 10_30; try 9_30, 11_30.
- (abandoned) 2026-11-25 overnight_cliff.sh in tmux died during prand_12_30 (1 of 6 rounds saved
      in cliff-1125-0107, prand_14_30 never ran). Superseded by the 11-27 cliffpin run below.
      Long runs: ALWAYS start them in tmux (VS Code disconnect can kill Claude's children).
      Push needs the user's credentials (`cd ~/Heart && git push` from their own terminal).
- [x] 2026-11-27 CLIFF + PIN SWEEP on a DIFFERENT c220g5 node (node0.kalab-328425), one session,
      data/matrix-c220g5-cliffpin-1127-2004, 45 W/pkg, N=599/side, PStateErrors 0. Power/MHz =
      turbostat rows with Busy%>50 (both packages summed).
        config        f0 / f1 ms     Δ       d     K99    slowdown  Bzy MHz  PkgW
        none          577.2/568.6  −1.49%  0.59    62      —        1659    89.6
        prand_8_30    627.5/622.5  −0.80%  0.41   131    +9.1%     1575    89.6
        prand_10_30   604.1/597.3  −1.13%  0.70    45    +4.9%     1625    89.5
        prand_12_30   590.6/585.3  −0.90%  0.50    86    +2.6%     1654    89.6
        prand_14_30   580.6/573.7  −1.18%  0.58    64    +0.7%     1680    89.6
        pin 12        804.4/804.9  +0.06%  0.04  ≥1500  +40.5%     1200    75.3
        pin 15        645.8/646.0  +0.03%  0.02  ≥1500  +12.7%     1500    83.3   ← BEST
        pin 18        573.8/569.5  −0.74%  0.45   109    −0.2%     1694    88.9
      (pin R = prand_R_R, i.e. HB_PSTATE_RATIOS=R; same code path and write rate as random.)
      FINDINGS:
      1. f_cap MOVES BETWEEN NODES of the same type: ≈1.65–1.70 GHz here vs ≈1.85 GHz on the
         11-25 node (same SKU/RAPL setting → silicon/thermal variation). Pin 18 asked 1.8 GHz,
         got 1.69 (throttled) → leaks. Pin 15 holds exactly 1.5 GHz at 83 W < 90 W cap → closed.
      2. The random-range result does NOT transfer: prand_8_30 was undetectable on the old node
         (d=0.07) but leaks here (d=0.41, K99≈2× baseline); 10_30 (0.24 before) is a full leak
         now. Every config that is ever above f_cap and runs at the cap leaks.
      3. "RANDOMIZED BEATS PINNING" IS NOT SUPPORTED. Security needs every epoch ≤ f_cap; under
         that constraint the fastest data-independent schedule is a fixed pin just under f_cap
         (here 15: closed at +12.7%). Any random range ≤ f_cap has a lower mean f ⇒ slower
         (e.g. 8–16 was +62%, 8–22 +34% on the old node). Ranges that reach above f_cap gain
         speed only by spending time throttled = leaking. Paper framing: Class 2 forcing works,
         but the operating point must be calibrated PER NODE (f_cap depends on the part and its
         RAPL cap), and randomization adds no security over a correctly calibrated pin.
      Caveat: d varies by ~±0.1 run-to-run (10_30 0.70 > none 0.59), so the 12_30/14_30 numbers
      are "full leak", not a ranking.
- [x] 2026-11-28 PIN EDGE (same node, data/matrix-c220g5-pinedge-1128-0036, 45 W, N=599/side,
      PStateErrors 0, fresh `none` in the same session):
        config        f0 / f1 ms     Δ       d     K99     slowdown  Bzy MHz  PkgW
        none          578.3/570.2  −1.40%  0.63    56       —        1658    89.6
        pin 16        609.5/608.7  −0.14%  0.09  ≳540*    +6.1%     1592    85.7
        pin 17        588.8/588.1  −0.12%  0.08  ≳540*    +2.5%     1647    87.9
      *d < 2·SE (0.116) ⇒ not significant; honest bound d < 0.08–0.09+0.116 ≈ 0.2 ⇒ K99 ≳ 540
      (script's 2.5k–3k is an extrapolation). Pin 15 was d=0.02, so 16/17 MAY carry a tiny real
      leak; needs more N (e.g. 3× rounds) to tell.
      EDGE: between 17 (undetectable, 87.9 W < 89.6 W cap, got 1.65 of 1.7 GHz) and 18 (d=0.45,
      at the cap, 1.69 GHz). Best measured point on this node: pin 17 → leak below detection at
      only +2.5% time (vs prand_8_30: d=0.41 at +9.1%). Pinning just under f_cap is nearly free.
      Next: more N at pins 16/17/15 to bound the residual; check margin across thermal states /
      a second node (f_cap differs per node, so the pin needs per-node calibration).
- [x] 2026-11-29 CLASS 4 NOISE RESULT (data/matrix-c220g5-noise-1129-1725, PL1 52/45 W, N=599/side,
      6 rounds; `round_stats.py` → round_stats.txt; CIs are over ROUNDS, see methodology note):
        config        f0 / f1 ms      Δ ms [95% CI]        σ_w    d [95% boot]     K99        slowdown
        none          579.9/572.6   −7.2 [−11.1,−3.4]    20.2   0.36 [0.23,0.48]   169         —
        noise_1000    604.3/590.6  −13.7 [−22.5,−5.0]    21.1   0.65 [0.35,0.92]    51        +3.7%
        noise_10000   678.6/670.7   −7.9 [−33.9,+18.1]   20.0   0.40 [0.03,1.34]   138       +17.1%
        noise_30000   769.5/757.0  −12.5 [−33.9,+8.9]    22.7   0.55 [0.03,1.22]    72       +32.4%
        noise_100000 1039.0/1047.7  +8.8 [−15.8,+33.3]  108.9   0.08 [0.00,0.25]  ≳350 (CI)  +81.1%
      FINDINGS:
      1. Up to +32% time, noise gives NO measurable reduction (d unchanged within CI; σ_w barely moves).
         Reason: the measurement is a batch makespan and the Go scheduler load-balances 300 goroutines
         over 40 threads, so makespan ≈ total work / 40 → all ~600 draws per sample average out
         (σ_n ≈ N/√12·√600/40 ≈ 5 ms at N=30 ms; measured ~10). Noise must grow ~√(batch) to matter.
      2. At 100 ms/ladder (noise > the decaps work itself) σ_w jumps 5× (23 → 109 ms): the batch gets
         lumpy and the makespan TAIL (last few goroutines' draws) dominates. Only here does d drop:
         d_meas 0.08 vs model d_pred = |Δ_ref|/σ_w = 0.07 → the model d = Δ/√(σ0²+σn²) holds; Δ itself
         is unchanged (CI includes −7.2). ⇒ the leak is still there; averaging needs ≈(σ/Δ)² ≈ 30× more
         samples (K99 ≈ 4–5k), each 1.8× slower. Weak defense: finite K99, quadratic in overhead at best.
      3. METHODOLOGY: per-round Δ varies far more than sampling error (baseline −11..−3 ms; with noise
         −46..+46 ms). Per-sample SE of d (≈0.058 at N=599, used in all earlier entries) UNDERSTATES the
         uncertainty → re-run round_stats.py on the Class 2 matrices before quoting "undetectable" bounds.
         The added between-round variance under noise is partly an artifact: f0/f1 run in SEPARATE
         processes (a real attacker against one server process would not pay it). Cause not identified.
      Power: all configs at the cap (pkg0 51.8 W, pkg1 44.8 W); busy MHz 1520–1675 (lower with more spin).
- [x] 2026-11-29 (setup for the above) 3rd c220g5 node (node0.kalab-328672). PACKAGE MISMATCH:
      at 45 W on both packages, pkg0 ran at 1070 MHz and pkg1 at 1570 MHz (same SKU). Baseline there
      (data/matrix-c220g5-noise-1129-1700, none only): 733/723 ms, Δ=−1.35%, pooled SD 36.6 ms
      (round means swing 660–760 ms), d=0.27 → too weak for a noise sweep, so it was stopped.
      Calibration (data/rapl-pkg-calib-*, `rapl_pkg_calib.sh`): pkg0 45/50/55/60/65 W →
      1037/1357/1704/2008/2213 MHz (~70 MHz/W); pkg1 at 45 W ≈ 1550. ⇒ use PER-PACKAGE PL1
      `hbctl.sh rapl-set-pkg 52 45` (new command). Paper point: "45 W" is not a portable operating
      point; even the two sockets of one node need separate calibration (cf. f_cap per node above).
      Sweep relaunched: `RAPL="52 45" class4_eval.sh` → data/matrix-c220g5-noise-1129-*, configs
      none, noise_1000/10000/30000/100000 (U[0,N µs] busy-spin per ladder; ~15 draws per CPU per
      ALL_DURATION sample, so per-sample noise SD ≪ N). Model to test: d = Δ/√(σ0²+σn²).
- (superseded) 2026-11-24 RANGE SWEEP plan ("dream result" = a security/performance DIAL):
      raise the random range into turbo so the 45 W cap SOMETIMES throttles → partial
      leak with K99 between 51 and undetectable (e.g. 100, 500, …). Configs:
      none, prand_8_30, prand_15_30, prand_18_30, prand_22_30, prand_26_30
      (ratio A..B = A×100..B×100 MHz, no worker pool), POWERLOG=1 (turbostat per config →
      <d>_power.txt; keep rows with Busy%>50 = attack phase, not the ~10 s setup).
      Output: defense/data/matrix-c220g5-range-<date>/ . Plot K99 and slowdown vs range.
      Remember: K99 is only trustworthy while d ≫ 0.058 (its SE at N=599); for d<~0.12
      report "≥ ~1500", not the script's extrapolated number.
- [x] 2026-11-27 Pinning comparison: done (pins 12/15/18, see cliffpin entry). Pinning wins.
- [ ] DVFS reaction time τ microbenchmark (not written yet).
- [x] 2026-11-25 (m510 again; c220g5 unavailable) CIRCL patch found and analysed: 10923e8 = CLN
      ciphertext validation in DeriveSecretB. It rejects 15/15 attack cts. See the "CIRCL's deployed
      Hertzbleed patch" section. Go 1.21.13 installed by hand on this node (setup-cloudlab.sh not run).
- [x] 2026-11-29 Ciphertext validation: end-to-end Decapsulate overhead (+11.7%) + sike_local
      run with validation (no leak) + toy enumeration (no zeros). See Class 1 RESULTS LOG.
- [ ] Turbo-off / pin-min Class 2 adopt runs (`hbctl.sh turbo off`).
- [ ] Compensating dummy-load (Class 3) still untested.

## Highest-value measurements still needed
1. DVFS reaction time τ and P-state transition latency on each CPU.
2. Averaging curve: signal distinguishability at K=1,10,100,1000,10000
   measurements (where does leakage emerge?).
3. Run on client + server + AMD (CloudLab) to generalize shared-domain claim.

## Full implementation plan across all 5 classes
IMPLEMENT (our code):
  - Class 3 pipeline interleave (have it; the NEGATIVE result)
  - Class 2 randomized forced-P-state (candidate; raise RAPL so it holds)
  - Class 4 noise injection (~20 lines; MEASURE its averaging curve to
    show it's defeated at high K — key "weak defense" evidence)
  - Class 1 blinding (SIKE coord randomization P'=P+[r]Q; hardest, best
    positive result; budget time)
ADOPT/REPRODUCE (run existing + measure overhead on our HW):
  - Class 1 ciphertext validation: diff unpatched CIRCL (1fc36...) vs
    current patched CIRCL main (DONE: commit 10923e8, CLN test, blocks attack ct);
    measure overhead (component estimate ≈13–15% on m510). Doubles as the input-validation case study.
  - Class 2 disable turbo: echo 1 > .../intel_pstate/no_turbo
  - Class 2 fix min freq: set scaling_max_freq=min
  - Class 2 Goldilocks: reproduce if S&P'26 artifact public, else cite
DESCRIBE + CITE (no code):
  - Class 1 masking (algorithm-specific, high human-effort)
  - Class 4 rate-limiting (analyze via averaging curve → time-to-key)
  - Class 4 restrict RAPL (stops power-read variant, not timing variant)
  - Class 5 key rotation (rotate interval R < recovery K → attack fails)

## The reused measurement (do FIRST)
Baseline AVERAGING CURVE: signal distinguishability at K=1,10,100,1000,
10000 measurements. Powers: noise-injection eval, rate-limit analysis,
key-rotation analysis, the formal section, and the baseline anchor.


## Class 1 — CIRCL validation (CLN test): remaining verification work
Done so far: commit 10923e8 found and analysed; cln_probe_test.go (5/5 honest pass,
15/15 attack cts rejected at CHECK 3); cost ESTIMATE from parts ≈ +13–15% of decaps (m510).
Priority order (do 1, 2 and 4a first):

1. EMPIRICAL LEAK CHECK (cheap, needed for the matrix)
   - sike_local at 45 W/pkg on c220g5 with validation enabled in DeriveSecretB, plus a
     same-session `none` run. Expect d≈0 (every attack ct rejected before the ladder).
   - NOTE for the write-up: reject skips the ~14 ms ladder+isogeny, so validated runs are
     much FASTER. Same for flip0 and flip1 ⇒ not a leak (depends only on the public ct).

2. REAL COST (cheap)
   - End-to-end Decapsulate on honest cts, with vs without validation (replaces the
     component estimate; CIRCL/paper say ~5–11%). Measure on c220g5 too (same HW as matrix).

3. IMPLEMENTATION vs SPEC (medium; most likely place for a real bug)
   - Differential test: SageMath reference CLN vs CIRCL Go code on random inputs + edge
     cases: X=0, Z=0, twist points, order 3^k with k<239, P=±Q, non-canonical encodings (≥p).
   - Go native fuzzing of DeriveSecretB on random x(P), x(Q), x(P−Q): every ACCEPTED input
     must have order exactly 3^239; no panics.
   - Hardcode e3 (137/159/239) instead of float math + a test asserting it. Small contribution.

4. COMPLETENESS (the open research question; De Feo et al. left it open)
   a. Toy-prime enumeration (SageMath): same SIDH structure over a tiny prime (e.g.
      p = 2^4·3^3−1 = 431, then a few others). Enumerate all (P, Q, P−Q); flag any input
      that passes CLN AND produces a secret-dependent projective zero for some key.
      None found = strong (not complete) evidence; one found = headline result.
   b. F_p-subfield trigger, same harness: inputs that pass CLN but send ONE key-bit branch
      into F_p (imaginary half stays 0 = persistent HW difference without a zero).
   c. Write the structural proof: valid basis ⇒ every ladder register is aP+bQ of 3-power
      order ⇒ never T (order 2) or O. Short paper-and-pencil proof for the paper.
   d. Scope gap to state: only side B (DeriveSecretB) is validated; static-A raw SIDH
      users are unprotected.

5. COMPARE WITH ALTERNATIVES (medium; fills the characterization axes)
   - 5fa296f (constant-time in-ladder cmov of a random point, the fix 10923e8 replaced):
     same leak + cost measurement. Case study: fix-inside-ladder vs reject-before-ladder.
   - Our blinding (P'=P+[r]Q, ladder 2.4× on m510): cost/effort/generality vs validation.
   - Generality (qualitative row, no experiment): CLN is SIKE-specific; does not transfer
     to ECDSA nonce, Kyber NTT, McEliece Hertzbleed targets.

### Class 1 validation — RESULTS LOG (append as results come in)
Code (2026-11-29, node0.kalab-328672 c220g5):
- `HB_VALIDATE=1` / `DefenseConfig.Validate`: port of upstream 10923e8 `PublicKeyValidation`
  into `p751/defense.go` (same checks, same order; `fp2IsZero` instead of upstream's `isZero`,
  which our base lacks; e3 by INTEGER math `e3ForBits`, asserted equal to the float formula for
  137/159/239). Hooked into `DeriveSecretB` in core.go exactly where upstream has it (reject →
  ss = crypto/rand, return). Counters `ValidateOK` / `ValidateReject` in DEFENSE_STATS.
- Tests `p751/validate_test.go`: TestE3MatchesFloat, TestValidationMatchesProbe (port == probe),
  TestValidationEndToEnd (honest ss unchanged, also with chunk+blind; attack ss random per call;
  counters), TestValidationRejectsAttackCts (30/30: bits 1,2,3,5,10,50,100,200,300,376 × 3 keys).
  All PASS.
- Matrix config `validate` (= HB_VALIDATE=1) in run_defense_matrix.sh.
- Bench `dh/sidh/validate_bench_test.go` (BenchmarkDecapsValidation, honest ct, needs -vet=off).
- Toy harness `defense/toy/toycln.c` (see 4a result below).

RESULT 2 — REAL COST (data/validate-cost-c220g5-1129-2129, honest SIKEp751 Decapsulate,
  single thread, 10 × 100 decaps per arm, RAPL stock 85 W):
    stock freq:      22.67 → 25.32 ms   +11.7% [95% CI +11.3, +12.1]
    HWP pinned 2.2G: 30.16 → 33.73 ms   +11.8% [CI ±0.0]   (3.57 ms ≈ 7.9 Mcycles)
  ⇒ +11.7–11.8% end to end, frequency-independent (pure work ratio). Component estimate on m510
  was +13–15% (close). Top of CIRCL's quoted ~5–11%.

RESULT 1 — LEAK CHECK (smoke, 5 iters): sike_local with HB_VALIDATE=1 → ValidateReject 1500/1500,
  ValidateOK 0; Ladders 2400 = 900 setup + 1500 re-encryption A-ladders ⇒ the secret-key B ladder
  NEVER runs in the attack loop. ALL_DURATION ≈ 245 ms vs ≈ 575 ms unvalidated (fast reject path,
  same for flip0/flip1). Full matrix (none + validate, PL1 52/45 W, 6 rounds × 100 × flip0/1):
  data/matrix-c220g5-validate-1129-2201.
  none (same session): 594.5/585.0 ms, Δ=−9.6 ms [−28.9,+9.8 over rounds], σ_w 29.7, d=0.32
    [0.02,0.98], K99≈208; pkg0 1635 MHz 51.8 W, pkg1 1579 MHz 44.8 W. Per-round Δ: −20.2 −6.7
    +22.3 −32.4 −14.4 −5.9. ⚠ ROUND 3 CONTAMINATED BY ME: the p=71 toycln run (40 threads,
    ~50 CPU-s) overlapped r3 f1 (σ 73 ms vs ~22 normal). Excluding r3: Δ=−15.9 ms, 5/5 negative
    ⇒ the leak is present in this session. LESSON: run NOTHING else on the node during a matrix.
  validate: 375.6/372.5 ms, Δ=−3.2 ms [−12.3,+6.0], p=0.41, σ_w 16.5, d=0.19 [0.01,0.60] (NOT
    significant); per-round Δ +6.8 −9.0 −17.2 +0.9 −2.9 +2.4 (mixed sign, vs baseline's 5/5
    negative). All 12 runs: ValidateReject 30000/30000, ValidateOK 0 (B ladder never executed).
    −36.6% time vs none (reject path skips ladder+isogeny; same for flip0/flip1 since it depends
    only on the public ct). pkg0 1642 MHz 51.7 W, pkg1 1596 MHz 44.5 W.
  ⇒ RESULT 1: NO DETECTABLE LEAK with validation, and mechanistically none is possible for this
    ct (secret-key ladder never runs). Statistically this run only bounds d < ~0.6 (round-level
    CI with 6 rounds); the mechanism (counters), not the d estimate, is the strong evidence.
    Caveat: the attacker CAN tell "rejected" from "accepted" by time (−37%), but that bit is a
    function of the public ct only.

RESULT 4a — TOY ENUMERATION (toycln.c, exact CIRCL x-only formulas over F_p2, C=1 as in
  DeriveSecretB; enumerates EVERY A ∈ F_p2 incl. singular ±2, every x of CLN-order 3^e3, every
  ordered pair passing check 2, both x3 roots of RecoverCoordinateA; then the CIRCL ladder for
  EVERY key with zero flags on all 6 register coords + all 19 xDbladd temporaries per step):
  p=71 (2^3·3^2−1, e3=2, 3 key bits): 35 curves / 68,040 accepted inputs (= 36 order-9 x × 27
    independent partners × 2 roots per curve, matches theory). All 35 supersingular; 0 ordinary,
    0 singular accepted. ZERO zeros of any kind for any key. Positive control (200k random inputs,
    all rejected, 99.9% at check 3): 0.89% have key-dependent zeros (registers 1154, temps 1773)
    ⇒ the probe detects them.
  p=107 (2^2·3^3−1, e3=3, 4 key bits, 16 keys; defense/toy/run107/out.txt, 31 s on 40 threads):
    53 curves / 8,345,592 accepted inputs (= 324 order-27 x × 243 independent partners × 2 roots
    × 53, exact). All supersingular; 0 ordinary, 0 singular. ZERO zeros of any kind, any key.
    Control: 2M random → 1,999,988 rejected (chk1 765, chk2 912, chk3 1,998,311), 0.806% with
    key-dependent zeros (regs 10,569, temps 16,116); 12 random inputs happened to be ACCEPTED,
    and those 12 also have no zeros.
  p=431 (2^4·3^3−1, e3=3, 16 keys; defense/toy/run431/out.txt, 23 min on 40 threads):
    215 curves / 33,854,760 accepted inputs (= 157,464 × 215, exact). All supersingular; 0
    ordinary, 0 singular. ZERO zeros of any kind, any key. Control: 2M random, all rejected
    (chk1 40, chk2 42, chk3 1,999,918); 0.051% with key-dependent zeros (regs 683, temps 1029).
  ⇒ RESULT 4a: across p = 71, 107, 431 (42.3M accepted inputs, ALL of them, every key), CLN-
    accepted inputs NEVER produce a zero in any ladder register or xDbladd temporary, while the
    same probe finds key-dependent zeros in rejected inputs. CLN also never accepted an ordinary
    or singular curve at these sizes. Strong (exhaustive at toy scale, not a proof) evidence that
    CLN is complete for the ZERO-VALUE channel. NOT covered: non-zero structured values (4b, the
    F_p-subfield / low-HW trigger), the A side, and anything beyond exact zeros.
    Caveats: toy e3 ≤ 3 (ladder 3–4 steps); larger e3 (p=647, e3=4) would need sampling.
  Note: every xDbladd temporary is zero only for points of order 1, 2 or 4 (X±Z=0 ⇔ x=∓1 order 4;
  4XZ=0 ⇔ T/O; etc.), none of which lie in E[3^e3] → explains why even temporaries never vanish.

SKIP: Lean/Coq proof (months) and SMT (no fit for 751-bit fields + group structure).
Toy-prime enumeration + written structural proof give most of the confidence.
Terminology: say "wrongly rejects honest ct" / "wrongly accepts malicious ct", never
bare "false positive/negative" (ambiguous).

## FINAL RUNS + PAPER FIGURES (ISPASS) — plan as of 2026-12-08, node type c220g1
Goal: one clean, reproducible dataset per figure. Main platform for new runs = c220g1
(Haswell-EP 2× E5-2630 v3, verify with `lscpu`). c220g5 data already collected = second
platform (reuse it; do not re-run unless a figure needs it).

### Run hygiene (applies to EVERY run below)
- Start every long run in tmux. Run NOTHING else on the node during a matrix (round 3 of the
  validate run was contaminated by a parallel toycln job).
- At the start of each data dir save: `hbctl.sh status`, `lscpu`, `uname -a`, microcode
  (`grep microcode /proc/cpuinfo | head -1`), node id, RAPL limits per package, date.
- Log power/frequency for every config (`POWERLOG=1`, turbostat; keep Busy%>50 rows).
- ROUND-ROBIN ORDER: outer loop = rounds, inner loop = configs (each round runs every config
  once, flip0 and flip1 alternating). This spreads thermal/session drift evenly over configs.
  If run_defense_matrix.sh loops configs outermost, add a ROUNDROBIN=1 mode first.
- Default size: 10 rounds × 100 iters × flip0/1 per config (6 rounds only bounded d < ~0.6).
- Stats: always `round_stats.py` (CIs over ROUNDS). Report d with its 95% bootstrap CI.
  Quote K99 only when the d CI excludes 0; otherwise report the lower bound from the CI's upper
  end (K99 ≥ (4.65/d_hi)²). Never quote the script's extrapolated K99 for d≈0.
- Commit each data dir right after its phase; the user pushes from their own terminal.

### Phase 0 — node bring-up (~30 min)
1. `setup-cloudlab.sh`, then `hbctl.sh pstate-check`. Expect no HWP → test the `msr` backend
   (IA32_PERF_CTL 0x199). Record HONORED / OVERRIDDEN in "Node findings". If OVERRIDDEN, stop
   Class 2 on this node (Classes 1/3/4 and the regime figures still run).
2. Per-core P-state check (Haswell-EP has per-core P-states): pin core A to min and core B to
   max with both busy, read APERF/MPERF on each. Different frequencies at once ⇒ per-core
   domains exist on this server (contrast with the i5-8250U shared domain). Record result.
3. `rapl_pkg_calib.sh` on both packages → busy MHz vs PL1. Pick per-package PL1 values that
   put the attack load clearly power-limited but above min frequency.
4. Quick baseline (`none`, 3 rounds) at that setting: need d ≥ ~0.4 before continuing.
   If weak, adjust PL1 per package and repeat.

### Phase 1 — operating regime (Fig 1, Fig 2)
- RAPL sweep, `none` only, 6 rounds per point, PL1 from stock down to where frequency hits
  min (e.g. stock, 70, 60, 55, 50, 45, 40, 35 W; same value on both packages after
  calibration offsets) → data/regime-c220g1-<date>/.
- Calibration curves from Phase 0.3 for both packages → data/rapl-pkg-calib-c220g1-<date>/.

### Phase 2 — microbenchmarks (Fig 3)
- `pstate_latency` with PERF_CTL on c220g1 (same pairs as c220g5: 12↔22, 16↔22, 22→max,
  max→min; use this CPU's ratios from MSR 0xCE) → data/pstate-latency-c220g1-<date>/.
- DVFS reaction time τ (NOT WRITTEN YET; write `microbench/dvfs_tau.c`): under the chosen
  power cap, switch all cores from a low-power loop (HW≈0 `or`) to a high-power loop
  (HW≈64) and back, sample APERF/MPERF every 100 µs, measure time until frequency reaches
  its new steady state. 50 transitions each direction. This replaces the unmeasured
  "~1 ms" in physics finding 2 — do not quote 1 ms in the paper until this exists.

### Phase 3 — main defense matrix (Fig 4–8), one session, round-robin
Configs (set f_cap from Phase 0.3; R = this CPU's ratio steps):
  none
  pin R for R = f_cap−3 … f_cap+1        (finds the edge on this node)
  prand min..max, prand min..f_cap        (shows randomization adds nothing)
  turbo_off (`hbctl.sh turbo off`), pin_min
  noise_1000, noise_10000, noise_30000, noise_100000
  chunk14, pipeline14 × W (W = physical cores of one socket)
  blind, validate
Estimate ≈ 15–25 min per config per 10 rounds ⇒ split into 2–3 overnight runs, EACH with its
own `none` included in the round-robin. Output data/matrix-c220g1-final-<part>-<date>/.
Also: end-to-end single-thread cost of every defense on honest decapsulation (no RAPL cap,
10 × 100 decaps per arm) → data/cost-c220g1-<date>/ (feeds the slowdown axis independent of
the attack load).

### FIGURES (scripts in defense/analysis/figures/figN_<name>.py → paper/figs/figN_<name>.pdf)
Style for all: single column 3.5 in wide, 8 pt fonts, colorblind-safe palette, same color per
defense class across every figure, error bars = 95% round-level CIs. Each script reads only
committed data dirs and prints the dirs it used. Add a `make figs` target.
Fig 1 Regime: d (with CI) and Δ% vs PL1 (Phase 1). Shows the leak window (leaks only when
      power-limited with headroom above min frequency). c220g1 + c220g5 sweep overlaid.
Fig 2 Calibration: busy MHz vs PL1 per package, for c220g1 and the 3rd c220g5 node.
      Shows that "45 W" is not portable across nodes or sockets.
Fig 3 Transition latency: CDF of P-state switch latency, c220g5 HWP vs c220g1 PERF_CTL,
      with ladder-chunk duration and measured τ marked as vertical lines.
Fig 4 Class 2 tradeoff (centerpiece): x = slowdown vs none, y = d (log K99 on a second axis),
      points = pins (labelled by GHz), random ranges, turbo_off, pin_min; f_cap shown.
      Shows the cliff and that the best pin sits just under f_cap.
Fig 5 Class 4 noise: d and per-sample σ vs noise level, with the model d = Δ/√(σ0²+σn²)
      as a line, and slowdown on a second axis.
Fig 6 Averaging curves: attacker accuracy vs measurements K (log x) for none, noise_100000,
      best pin, validate. Noise climbs back to 99%; pin and validate stay at chance.
Fig 7 Summary (four axes): scatter of slowdown (x) vs residual d upper bound (y) for every
      defense, colored by class; marker shape = developer effort (low/med/high); a small
      table beside it for backward compatibility. Pareto front highlighted.
Optional Fig 8 Class 3: d and slowdown for none, chunk14, pipeline14×W (negative result),
      and the per-core P-state check from Phase 0.2.
Tables (not plots): Table 1 platforms; Table 2 taxonomy with per-class verdict; Table 3
toy enumeration counts (p = 71/107/431).

### Order of work
Phase 0 → Phase 1 → Phase 2 → Phase 3 part 1 (none, pins, prand, turbo_off, pin_min) →
part 2 (noise, chunk, pipeline) → part 3 (blind, validate) → cost runs → figure scripts.
Also re-run round_stats.py on the old c220g5 Class 2 matrices (cliffpin-1127, pinedge-1128)
before any c220g5 number goes into a figure.
### FINAL RUNS — STATUS + RESULTS LOG (c220g1 node0.kalab-330921, started 2026-12-08)
RESUME: `tmux attach -t final` (log ~/final.log). `run_final.sh` chains regime → micro → p3a → p3b →
p3c → cost and commits each data dir locally (user pushes). Re-run a subset with STEPS="p3b p3c cost".
Figures: `make figs` (hertzbleed/Makefile) → paper/figs/figN_*.{pdf,png}; Fig 1 and Fig 7 are DOUBLE
column (7.16 in); each figure uses its own validated palette/form (user asked for varied styles).
Tooling added: ROUNDROBIN=1 in run_defense_matrix.sh (+ pin_R, turbo_off, pin_min, pipeline14xW;
msr nodes: passive+PERF_CTL preset for pin/prand, active otherwise), final_matrix.sh, regime_sweep.sh,
phase2_micro.sh, microbench/dvfs_tau.c, cost_eval.sh + BenchmarkDecapsEnv, analysis/turbostat_parse.py,
analysis/dvfs_tau_stats.py, analysis/cost_stats.py; round_stats.py now also prints a per-round MEDIAN Δ.
BUG FIXED: turbostat (kernel 5.4) prints one row PER CPU with -s Package,...; the old awk filters kept
only each package's first CPU and could catch sike_local's single-threaded setup on cpu0. Use
turbostat_parse.py (per-package busy-weighted MHz). Old c220g5 calib numbers re-checked: unchanged
except one point (55 W pkg1).

Phase 0 (DONE): pstate-check HONORED via IA32_PERF_CTL (no HWP), ratios 12 (min) / 24 (base) / 32 (turbo).
  Per-core P-states EXIST (percore-c220g1-1208-0025): two busy cores on one package at 1200 and
  3156 MHz simultaneously; requests above base give opportunistic max turbo.
  Calibration (rapl-pkg-calib-c220g1-1208-0026, both pkgs same PL1): attack load NOT power-limited
  ≥ 50 W (2.59 GHz, 51 W/pkg); 45 W 2.43/2.47, 40 W 2.20/2.25, 35 W 1.90/1.95, 30 W 1.63/1.66,
  25 W 1.26/1.37 GHz (~55 MHz/W). Packages match within ~50 MHz on this node.
  Baseline 35 W/pkg (baseline-c220g1-1208-0041, 3 rounds): Δ −13.9 ms (−1.46%), d 0.86 [0.79,0.99],
  K99≈29. f_cap ≈ 1.92–1.96 GHz (ratio 19) → chosen operating point PL1 = 35 W on both packages.
Phase 1 (DONE, regime-c220g1-1208, 12 PL1 × 6 rounds, round-robin):
  no leak at 85/52 W (d 0.04/0.01); appears at 49 W (d 0.20 [0.12,0.31]), 46 W 0.36, then 0.5–1.0 down
  to 22 W. NO lower edge on c220g1: at 22 W pkg0 runs 917 MHz (< 1.2 GHz min ⇒ RAPL clock modulation)
  and d = 1.17 (largest). Contrast c220g5 35 W (d≈0.08, 3×40 iters). Reproducible ZIGZAG in d vs PL1
  (40 W 1.02, 37 W 0.50, 34 W 0.86, 31 W 0.47, 28 W 0.93; tight CIs, round-robin ⇒ not drift).
  Cause unknown (P-state bin aliasing?); a 1 W-step sweep 28–40 W would test it.
Phase 2 (DONE): PERF_CTL latency (pstate-latency-c220g1-1208, cpu4, 8 pairs × 50): ~uniform 20–540 µs,
  median 230–340 µs — same shape as c220g5 HWP (PCU ~500 µs tick). Finding 3's "20–70 µs" does NOT hold
  on either server. DVFS τ (dvfs-tau-c220g1-1208, same AVX2 instructions, zero vs random operands, 3 s
  phases × 50 each way): data alone moves steady f by 250–285 MHz at 35/30 W (0 at stock, where power
  moves 43→49 W instead). Response is a STAIRCASE of 100 MHz ratio steps at ~1–2, ~10, ~20–30, ~45 ms,
  overshoot, settled by ~100 ms: τ10 1.6–11 ms, τ63 19–44 ms, τ90 31–78 ms (median 37 ms at 35 W).
  ⇒ replace finding 2's "~1 ms" with "tens of ms" (strengthens it).
Phase 3 part 1 (superseded partial note, see FINAL below; at 5/10 rounds): pins 16–19 closed (Δ and median-Δ CIs include 0),
  pin 19 = +2.4% (1.90 GHz exactly, 32.7 W < 35 W cap); pin 20 leaks d≈0.6 (throttled to 1.98 GHz);
  prand_12_32 leaks d≈0.7; turbo_off leaks d≈0.5 (still power-limited); prand_12_19 borderline.
  Same cliff as c220g5 (second platform, older microarchitecture).
c220g5 Class 2 re-analysis with round_stats (cliffpin-1127, pinedge-1128): pins 15/16/17 non-significant,
  honest bounds d < 0.16 (pin 17, K99 ≥ 845), 0.22 (pin 16, ≥ 450), 0.16 (pin 15, ≥ 845); pin 12 ≥ 1100.
Methodology note: per-sample ALL_DURATION is heavy-tailed (excess kurtosis 20–40 for none/prand) ⇒
  SD-based d UNDER-states attacker power (within-round midpoint classifier: 79% at K=1 vs Φ(d/2)=65%).
  K99 from d is conservative for the attacker; always also check the median Δ (round_stats prints it).

#### FINAL (2026-12-08 20:05, ALL_FINAL_DONE; every dir committed locally, user pushes)
All numbers: round_stats over 10 rounds × 100 iters × flip0/1, PL1 35 W/pkg, each part vs its own `none`.
"slow" = attack-load batch vs none; "cost" = honest single-thread Decapsulate at stock RAPL (cost-c220g1-1208).
K99 bounds quoted from the figure scripts (bootstrap seed differs slightly from round_stats.txt, e.g. 3623 vs 3795).
  part 1 (none d=0.70 [0.61,0.84], K99 45):
    pin 1.6/1.7/1.8/1.9  slow +21.9/+14.9/+8.5/+2.5%  d 0.11/0.06/0.16/0.01  all n.s.  K99 ≥ 457/1724/153/3623
    pin 2.0              slow −2.1%  d 0.58 [0.41,0.75]  LEAKS (throttled)
    prand 12–32 −2.7% d 0.76 LEAKS; prand 12–19 +17.7% d 0.06 [0,0.14] n.s. (median Δ +1.6 [+0.9,+2.4] ms,
      opposite sign — mention as caveat); turbo_off −3.5% d 0.59 LEAKS; pin_min +61% d 0.22 [0,0.55] n.s. (noisy)
  part 2 (none d=0.85): chunk14 +0.2% d 0.79, pipeline14x8 +4.3% d 0.76 (both leak; Class 3 negative);
    noise 1/10/30 ms +1/+9/+21% d 0.76/0.75/0.53 (leak); noise 100 ms +48% d 0.10 [0.01,0.20] n.s.,
    Δ unchanged (−11.7 vs −13.3 ms), σ_w 16→122 ms ⇒ hidden not removed, K99 ≥ 551 (model d=Δ/σ_w holds).
  part 3 (none d=0.85): blind +39% d 0.10 [0.01,0.20] n.s. (K99 ≥ 568); validate −36% d 0.04 [0,0.10]
    n.s. (K99 ≥ 2167; mechanism = B ladder never runs).
  cost (single request, stock turbo): validate +10.5%, blind +35.9%, chunk14 −1.4% (n.s.), pipeline14x8 +78%,
    noise 1/10/30/100 ms +1/+30/+99/+331%, pins 1.6–2.0 +96..+56% (pin 1.9 +64%), prand_12_32 +61%,
    prand_12_19 +106%, turbo_off +30%, pin_min +160%. ⇒ PAPER POINT: Class 2 pins are cheap only when the node
    is already power-capped (+2.5% under load) but expensive for a lone request that would otherwise turbo
    (+64%). Ladder bench: ref 2.94 ms, chunk14 2.93, pipeline14x4 8.9, blind 8.99 ms (≈ chunk 352 µs at 1.9 GHz).
  Figures: `make figs` → paper/figs/fig1..fig8 (.pdf/.png), all rendered from these dirs and checked visually.

#### c220g5 FINAL (2026-12-09, node0.kalab-331091, ALL_FINAL_C220G5_DONE 13:00; dirs committed locally)
Re-ran every c220g5 dataset used in Fig 1–5 at the c220g1 sample counts (`run_final_c220g5.sh`, PL1 45 W/pkg,
round-robin, round_stats). phase2_micro.sh is now HWP-aware (presets via `hbctl.sh hwp lo`, no passive mode).
  calib (rapl-pkg-calib-c220g5-1209-0132, both pkgs swept 85→25 W, 30 iters): NOT power-limited ≥ ~62 W (2.47 GHz,
    62 W/pkg); 45 W 1.88/2.00 GHz (pkg0/pkg1, 122 MHz apart); 35 W 1.22/1.43; pkg0 hits 0.8 GHz at ~30 W.
    Previous c220g5 node at 45 W: 1.04 GHz ⇒ same SKU, 845 MHz node-to-node spread. f_cap here ≈ ratio 18.
  regime (regime-c220g5-1209, 85 60 55 52 49 46 43 40 37 34 31 28 W × 6 rounds): window 55 → 31 W, peak 46 W d 0.94
    [0.87,1.00]; 60 W d 0.07 n.s.; 28 W (pkg0 at floor) d 0.09 [0,0.41] n.s. ⇒ c220g5 HAS a lower edge (c220g1 not).
    Same zigzag as c220g1 (49 W 0.26 between 46 W 0.94 and 52 W 0.47). Stock 85 W: small OPPOSITE-sign gap
    +0.41%, d 0.15 [0.06,0.27] (caveat, not the Hertzbleed direction).
  micro: pstate-latency-c220g5-1209 (HWP, 8 pairs × 50) median 317 µs (c220g1 285); dvfs-tau-c220g5-1209 at 45 W
    τ90 28–51 ms (c220g1 35 W: 32–45 ms) ⇒ "tens of ms" holds on both platforms.
  part 1 (matrix-c220g5-final-1-1209, none d 1.73 [1.56,1.93], Δ −18.8 ms, K99 7):
    pin 1.5/1.6/1.7/1.8  slow +28.9/+20.9/+13.8/+7.4%  d 0.01/0.02/0.00/0.01  all n.s.
    pin 1.9  +2.7%  d 0.44 [0.31,0.55] LEAKS (pkg0 throttled to 1866 MHz) ⇒ edge exactly at calibrated f_cap.
    prand 8–30 +17.7% d 0.07 [0,0.17] n.s.; prand 8–18 +56% d 0.02 n.s.; pin_min (0.8) +136% d 0.00 n.s.
    turbo_off +169% d 0.00 n.s. — ARTIFACT-LIKE: on this node no_turbo=1 + 45 W PL1 drops ALL cores to 700 MHz
    at only ~29 W/pkg (reproduced by hand; turbo off at stock RAPL runs 2.15 GHz). c220g1 turbo_off just leaked.
    Fig 4 labels it "turbo off → 0.7 GHz".
  part 2 (matrix-c220g5-final-2-1209, none d 0.81 [0.53,1.12], Δ −9.0 ms — session drift vs part 1):
    noise 1/10/30/100 ms slow +1.4/+14.8/+37.1/+91.8%  d 0.95/0.75/0.27/0.01; 100 ms n.s. [0,0.06]. Noise costs
    ~2× more on c220g5 than c220g1 (+48% at 100 ms).
  Figures updated: Fig 1 (full c220g5 curve), Fig 2 (both c220g5 pkgs + previous node dashed), Fig 3 (new latency
  dir), Fig 4(b) (final-1, off-scale points drawn at the right edge), Fig 5 (final-2, c220g5 slowdown in (c)).
  Old c220g5 dirs (rapl-sweep-1124, pstate-latency-1124, cliffpin/pinedge, noise-1129) are no longer read by figures.


## Class 1 additions (2026-12-09)
- Blinding (HB_BLIND=1): already implemented; ADD to the Phase 3 matrix leak run (expect d≈0:
  random r makes m' = m − r unknown to the attacker, so planted zeros land off-target).
  Report as prototype: big.Int scalar math is not constant-time.
- NEW: randomized projective coordinates (HB_PROJRAND=1): before the ladder, multiply X and Z
  of P, Q, P−Q by a fresh random nonzero λ ∈ F_p² (crypto/rand). ~10 lines in defense.go +
  correctness test (same shared secret). EXPECT FAIL: zero-value points are invariant
  (λ·0 = 0; Goubin 2003, "refined power analysis"). Add to the Phase 3 matrix.
- NEW: masked F_p² multiplication microbenchmark (2-share additive masking, fresh randomness
  per multiplication). Benchmark vs plain mul; estimate the masked ladder+isogeny cost from
  operation counts. Do NOT mask the full ladder (out of scope); report as an estimate.
### Class 1 additions — RESULTS (c220g5 node0.kalab-331091, 2026-12-09 15:41→17:08, ALL_CLASS1_DONE)
Runner: `defense/scripts/run_class1.sh` (tmux; steps leak cost mask; defaults PL1=45 NODE=c220g5).
**Rerun on c220g1:** `PL1=35 NODE=c220g1 bash defense/scripts/run_class1.sh` → dirs
matrix-c220g1-class1-*, cost-c220g1-class1-*, masking-c220g1-*; `make figs` then draws both nodes in Fig 9.
Code: defense.go (HB_PROJRAND, randomizeProjective), defense_test.go (ProjRand tests),
masking_bench_test.go (maskedMul/Sqr + BenchmarkMasking/DecapsParts), opcount*.go (`-tags hbcount`),
analysis/masking_estimate.py, figures/fig9_class1.py (Fig 9). fig3/fig7 cost glob now 'cost-c220g1-[0-9]*'.
- Leak (matrix-c220g5-class1-1209, 10 rounds × 100, 45 W/pkg, round-robin):
  none d 0.81 [0.65,0.97] Δ −10.1 ms K99 33 | blind d 0.14 [0.01,0.42] p 0.38 n.s. (+40% attack load) |
  **projrand d 0.73 [0.54,0.92] Δ −9.6 ms, LEAKS (as expected: λ·0 = 0)** (+0.6%) |
  validate d 0.03 n.s. (−36% attack load: the attack ciphertexts are rejected early).
- Cost, honest decaps, stock (cost-c220g5-class1-1209; none 22.30 ms): blind +38.9% [38.2,39.5],
  projrand +0.1% [−0.3,0.6], validate +11.6% [11.0,12.1].
- Masking (masking-c220g5-1209): mul 488→2548 ns ×5.22, sqr 355→1799 ns ×5.06, add ×2.05, rand_fp2 437 ns.
  Op counts: ladder M 3025 S 1134 I 1; derive_b (ladder+isogeny) M 13829 S 8385 I 3; F_p² mul/sqr/inv = 93% of time.
  Estimate: ladder 2.16→10.75 ms (×4.98), derive_b 10.88→53.95 ms (×4.96) ⇒ decaps ≥ +193% (LOWER BOUND:
  cswap Boolean→arithmetic share conversion not modelled; ESTIMATE, the full ladder is not masked).
- Tests: TestProjRand* + TestMaskedFp2MulSqr PASS (tests.txt).
### Class 1 additions — RESULTS c220g1 (node0.kalab-331192, 2026-12-09 20:30→23:06, ALL_CLASS1_DONE)
Fresh node: ran setup-cloudlab.sh first (pstate-check HONORED). `PL1=35 NODE=c220g1 run_class1.sh`.
- Leak (matrix-c220g1-class1-1209, 10 rounds × 100, 35 W/pkg, round-robin):
  none d 0.71 [0.62,0.79] Δ −13.7 ms | blind d 0.05 [0.00,0.15] n.s. (+40% attack load) |
  **projrand d 0.74 [0.68,0.81] Δ −14.9 ms LEAKS** (+0.2%) | validate d 0.01 [0,0.05] n.s. (−36%).
- Cost (cost-c220g1-class1-1209; none 29.67 ms): blind +38.2% [37.6,38.7], projrand −0.1% [−0.6,0.5],
  validate +11.7% [11.3,12.2].
- Masking (masking-c220g1-1209): mul 652→3423 ns ×5.25, sqr 487→2367 ns ×4.86, add ×2.04, rand_fp2 553 ns.
  ladder 2.87→14.34 ms (×5.00), derive_b 14.84→72.54 ms (×4.89) ⇒ decaps ≥ +194% (lower bound, estimate).
- ⇒ Both nodes agree on every Class 1 verdict and cost to within ~1 point. Fig 9 redrawn with both nodes.

## GOLDILOCKS-STYLE ONLINE SCHEDULER (c220g1 only) — for Fig 4 (Class 2) and Fig 8 (summary)

### Goal
Evaluate a simplified, user-space, Goldilocks-style online scheduler [Chun et al., S&P'26] that
steps the P-state down whenever the power cap binds, and compare it to calibrated pinning.
Questions to answer with numbers:
1. Which P-state does it converge to? (Expect 1.9 GHz = our calibrated pin on c220g1 at 35 W/pkg.)
2. How long does convergence take, and how many step-downs?
3. Does it leak during convergence (cold) and after convergence (warm)? Report d, 95% CI, K99.
4. Cost: attack-load slowdown (cold and warm) and honest single-decaps cost (see below).
Call it "Goldilocks-style" everywhere. It is NOT Goldilocks: no cooldown, no revisits,
no leakage bound.

### Platform
- c220g1 ONLY, PL1 = 35 W per package (same as the rest of the Class 2 matrix), set via hbctl.sh.
- `modprobe msr`, run the daemon as root.
- P-state control: IA32_PERF_CTL (0x199), ratio in bits 15:8, written to EVERY logical CPU
  (both SMT siblings), same as the pin defenses.

### Daemon: tools/gl_sched.c (new; C, no dependencies)
- Start: write ratio 32 (3.2 GHz) to all logical CPUs.
- Every 1 ms (clock_nanosleep, absolute deadlines): for each physical core, read APERF (0xE8)
  and MPERF (0xE7) via pread on /dev/cpu/N/msr; actual_MHz = base_MHz(2400) * dAPERF/dMPERF.
  Use one logical CPU per physical core to cut MSR reads.
- Throttle rule (Goldilocks's AMD rule): if ANY core's actual_MHz < requested_MHz - 50 for 5
  consecutive samples → step requested ratio down by 1 on ALL logical CPUs, reset the counters.
  Never step up. Floor = ratio 12 (1.2 GHz).
- Log CSV to $OUT/gl_traj_<config>_<round>.csv: t_ms, requested_ratio, pkg0_mean_MHz,
  pkg1_mean_MHz, step_event(0/1). Flush on exit.
- SIGTERM: stop, leave the P-state as is (hbctl reset handles restore between configs).
- Pin the daemon to CPU 0 (sched_setaffinity). Record its own CPU time (getrusage) at exit.

### New matrix configurations (add to run_defense_matrix.sh, same round-robin)
Run in ONE session with: `none`, `pin19`, `gl_warm`, `gl_cold`. 10 rounds × 100 batches/side,
identical to the existing Class 2 rows. hbctl reset between configurations.
- `gl_cold`: before EVERY batch, restart gl_sched from ratio 32. Each batch therefore runs
  while the scheduler is converging (worst case for the defense).
- `gl_warm`: at the start of the config's slot in each round, start gl_sched and run the
  attack load (unmeasured) for 60 s so it converges; then measure the 100 batches/side with
  the daemon still running and NOT restarted.
- Library dispatcher: no defense (upstream code path). The defense is the daemon only.

### Honest cost (single decapsulation, default PL1, 1 thread, same harness as other honest costs)
Measure TWO numbers and report both:
- `gl_honest_cold`: daemon started fresh at the default power limit (no throttling expected,
  so it should stay at 3.2 GHz; expected cost ≈ 0).
- `gl_honest_after_attack`: daemon left in the state it reached after the gl_warm run
  (expected ≈ 1.9 GHz, so cost ≈ pin19's +64%). This shows the scheduler does not recover
  turbo without revisits.

### Sanity checks (stop and report if any fail)
1. Converged ratio in every gl_warm round equals the calibrated c220g1 pin (19). If it lands
   at 18 or 20, report it; do not tune the rule.
2. turbostat during gl_warm: busy MHz ≈ requested (within 50 MHz), package power < PL1.
3. Daemon CPU time < 1% of wall time. If higher, report it (it is overhead of the defense).
4. Baseline `none` d in this session within the range of earlier c220g1 baselines (0.70–0.85).

### Outputs
- `round_stats.py` on gl_cold, gl_warm, none, pin19: d, 95% bootstrap CI over rounds, K99
  (≥ bound if not significant), attack-load slowdown vs `none` in the same session.
- From the trajectories: converged ratio per round, time to converge (start → last step-down,
  median and max over rounds), number of step-downs.
- Print one summary block with all numbers above, ready to quote in the paper.

### Figures (update existing scripts; do not create new figures)
- fig4_class2 panel (a) c220g1: add gl_warm and gl_cold as a new marker
  (e.g. down-triangle, filled = warm, hollow = cold), legend "Goldilocks-style (online)".
  Panel (b) c220g5 unchanged; caption note: "Goldilocks-style: c220g1 only."
- fig7_summary (paper Fig 8): add both points to panel (a) (Class 2 color, medium-effort
  marker: new daemon code) and two rows to the table in panel (b):
  "GL-style, warm" and "GL-style, cold"; scope "node-wide, root"; K99; cost column =
  gl_honest_cold (and note gl_honest_after_attack in the caption or a footnote).
  Recompute the Pareto front with the new points.
- Keep all other points and styling unchanged. Regenerate PNGs at the same size.

### Time budget
Implement + test daemon: ~1–2 h. Matrix: 4 configs × 10 rounds, the same as one Class 2
session plus 60 s convergence per gl_warm slot. Report the estimated wall time before starting.

### GOLDILOCKS-STYLE — RESULTS (c220g1 node0.kalab-331701, 2026-12-16, ALL_GL_DONE; dirs committed locally)
Run: `defense/scripts/run_gl.sh` → matrix-c220g1-gl-1216 (none pin_19 gl_warm gl_cold, 10 rounds, 35 W/pkg,
round-robin) + cost-c220g1-gl-1216 (`gl_honest.sh`). Summary: `analysis/gl_summary.py MATRIX COST` →
matrix-c220g1-gl-1216/gl_summary.txt. Pilot (3×90 s): data/gl-pilot-c220g1-1216.
Code: defense/tools/gl_sched.c (+Makefile), sike_local HB_GL_RESET_PID hook (SIGUSR1 restart before every
batch, outside the timed region), run_defense_matrix.sh configs gl_warm/gl_cold (intel_pstate passive).
- none d 0.64 [0.54,0.75] Δ −14.1 ms (this node; K99 53). pin_19 LEAKS here: d 0.71 [0.63,0.82], −2.5%
  (this node's f_cap ≈ 1.8 GHz: none runs 1.80–1.86 GHz; pin 1.8 holds at 33 W — see pinmore-1216).
- gl_warm: d 0.00 [0.00,0.08] n.s., K99 ≥ 3352, slowdown +14.9%. Converged ratio per round
  [16,17,16,16,17,16,16,16,16,16] (1.6–1.7 GHz, 2–3 bins BELOW f_cap); attack start → last step median
  358 ms (max 973); 15–16 step-downs; 0 steps during measurement; measured MHz = requested (95th pct gap 2 MHz),
  29–30 W/pkg < 35 W.
- gl_cold: d 0.11 [0.07,0.15], Δ −4.1 [−5.8,−2.5] ms SIGNIFICANT ⇒ LEAKS (K99 1851, ~35× baseline),
  slowdown +0.7%, σ_w 38 ms. 2000 batches: end ratio 17 (1635), 16 (348), 22–26 (17: first batch after the
  ~16 s setup, the 1 s RAPL window still has budget); reset → last step median 239 ms (max 711).
- Honest cost (1 thread, default PL1, vs none 30.0 ms): pin_19 +65.8%; gl_honest_cold +22.1% [19.3,24.9]
  (NOT ≈0: the bench drops the daemon to ratio 24–30 within 0.5 s — turbo-bin limits with several busy
  cores, not the power cap); gl_honest_after_attack +101.6% [95.2,108.0] (stays at 16: no revisits).
- Sanity checks: 1 FAIL (16/17, not 19; overshoot because 5×1 ms reaction < RAPL/DVFS τ of tens of ms);
  2 PASS; 3 FAIL (daemon 19% of one CPU = 0.6% of the 32-CPU node; 32 MSR reads/ms, each an IPI);
  4 FAIL marginally (none d 0.64 vs 0.70–0.85; this node's baselines are 0.56–0.65).
- Figures: fig4 (a) down-triangles (filled warm, hollow cold; from matrix-c220g1-gl-*, slowdown vs that
  session's none); fig7 rows "GL-style, warm/cold", cost = gl_honest_cold, footnote ² = after_attack.
  Pareto front unchanged (gl_warm dominated by pin 1.9 of final-1; gl_cold leaks).
