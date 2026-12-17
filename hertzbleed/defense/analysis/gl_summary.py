#!/usr/bin/env python3
"""Summary block for the Goldilocks-style scheduler run (CLAUDE.md "GOLDILOCKS-STYLE ONLINE SCHEDULER").

  gl_summary.py MATRIX_DIR [COST_DIR]

Leak: round_stats on none, pin_<CAL_PIN>, gl_warm, gl_cold (d, 95% bootstrap CI over rounds, K99 or its
bound, slowdown vs the same session's none). Trajectories (gl_traj_<cfg>_r<r>.csv.gz):
  gl_warm: per round converged ratio, time to converge = attack start → last step-down (attack start =
           first sample where both packages have a busy core), step-downs, step-downs after warm-up.
  gl_cold: per batch (segment between SIGUSR1 resets) end ratio, reset → last step-down, step-downs.
Sanity checks 1–4 and the honest cost (cost_stats on COST_DIR/raw.txt)."""
import glob
import gzip
import math
import os
import re
import subprocess
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import round_stats  # noqa: E402
import turbostat_parse  # noqa: E402

# per node type (taken from the matrix dir name): calibrated pin, PL1/pkg, range of earlier `none` d
NODE = {'c220g1': (19, 35.0, (0.70, 0.85)),   # c220g1 pin 1.9 GHz at 35 W/pkg (original node)
        'c220g5': (18, 45.0, (0.80, 1.75))}   # c220g5 pin 1.8 GHz at 45 W/pkg (final-1-1209); none d 0.81–1.73
CAL_PIN, PL1, BASE_RANGE = NODE['c220g1']


def traj(path):
    rows = []
    with gzip.open(path, 'rt') as f:
        next(f)
        for line in f:
            t, r, p0, p1, st, rs = line.strip().split(',')
            rows.append((float(t), int(r), float(p0), float(p1), int(st), int(rs)))
    return rows


def k99s(r):
    if r['d_lo'] > 0 and r['delta_hi'] * r['delta_lo'] > 0:  # significant
        return f"{(4.65 / r['d']) ** 2:.0f}"
    return f"≥ {(4.65 / r['d_hi']) ** 2:.0f}" if r['d_hi'] > 0 else '∞'


def main(d, cdir=None):
    global CAL_PIN, PL1, BASE_RANGE
    node = 'c220g5' if 'c220g5' in os.path.basename(d) else 'c220g1'
    CAL_PIN, PL1, BASE_RANGE = NODE[node]
    rng = lambda: np.random.default_rng(1)  # noqa: E731
    R = {c: round_stats.analyse(d, c, 100, rng()) for c in ('none', f'pin_{CAL_PIN}', 'gl_warm', 'gl_cold')}
    ref = R['none']
    print(f'== Goldilocks-style scheduler, {os.path.basename(d)} ({node}, {PL1:.0f} W/pkg)')
    print('-- leak (round_stats, 95% bootstrap CI over rounds; slowdown vs same-session none)')
    for c, r in R.items():
        if r is None:
            print(f'{c:8s} n/a'); continue
        sl = ((r['mean0'] + r['mean1']) / (ref['mean0'] + ref['mean1']) - 1) * 100
        print(f"{c:8s} rounds={r['rounds']:2d} Δ={r['delta']:+6.2f} ms [{r['delta_lo']:+.2f},{r['delta_hi']:+.2f}] "
              f"σ_w={r['sd_w']:5.1f} d={r['d']:.2f} [{r['d_lo']:.2f},{r['d_hi']:.2f}] K99 {k99s(r):>7s} "
              f"slow={sl:+6.1f}%")

    print('-- gl_warm trajectories (per round)')
    conv, tconv, nsteps, late, gap = [], [], [], [], []
    for f in sorted(glob.glob(f'{d}/gl_traj_gl_warm_r*.csv.gz'), key=lambda p: int(re.search(r'_r(\d+)', p)[1])):
        rows = traj(f)
        both = [not math.isnan(x[2]) and not math.isnan(x[3]) for x in rows]
        # attack start = first sample with a busy core on BOTH packages after the first 5 s
        # (sike_local's setup is ~16 s single-threaded; earlier blips are the previous process exiting)
        t_att = next((x[0] for x, bb in zip(rows, both) if bb and x[0] > 5000), None)
        meas = [(x[1], x[2], x[3]) for x, b in zip(rows, both) if b and x[0] > 60000]
        gap.extend(max(abs(p0 - r * 100), abs(p1 - r * 100)) for r, p0, p1 in meas)
        st = [t for t, _, _, _, s, _ in rows if s]
        last = st[-1] if st else 0
        conv.append(rows[-1][1]); nsteps.append(len(st))
        late.append(sum(1 for t in st if t > 60000))
        tconv.append(last - t_att if t_att is not None else float('nan'))
        print(f"  {os.path.basename(f)}: final ratio {rows[-1][1]}, steps {len(st)}, attack start {t_att / 1e3 if t_att else float('nan'):.1f} s, "
              f"last step {last / 1e3:.3f} s → attack-start→last-step {tconv[-1]:.0f} ms, steps after warm-up {late[-1]}")
    if conv:
        print(f"  converged ratio per round: {conv}; time to converge (attack start → last step) median "
              f"{np.nanmedian(tconv):.0f} ms, max {np.nanmax(tconv):.0f} ms; step-downs median {np.median(nsteps):.0f} "
              f"(max {max(nsteps)}); step-downs during measurement: {sum(late)}")

    print('-- gl_cold trajectories (per batch = segment between resets)')
    seg_ratio, seg_t, seg_n = [], [], []
    for f in glob.glob(f'{d}/gl_traj_gl_cold_r*.csv.gz'):
        rows = traj(f)
        starts = [i for i, x in enumerate(rows) if x[5]]
        for a, b in zip(starts, starts[1:] + [len(rows)]):
            seg = rows[a:b]
            st = [x[0] for x in seg[1:] if x[4]]
            seg_ratio.append(seg[-1][1]); seg_n.append(len(st))
            seg_t.append((st[-1] - seg[0][0]) if st else 0.0)
    if seg_ratio:
        u, c = np.unique(seg_ratio, return_counts=True)
        print(f"  batches {len(seg_ratio)}; end-of-batch ratio counts {dict(zip(u.tolist(), c.tolist()))}; "
              f"reset→last step median {np.median(seg_t):.0f} ms (max {max(seg_t):.0f}); steps/batch median "
              f"{np.median(seg_n):.0f} (max {max(seg_n)})")

    print('-- sanity checks')
    ok1 = conv and all(c == CAL_PIN for c in conv)
    print(f"  1 converged ratio == {CAL_PIN} in every gl_warm round: {'PASS' if ok1 else 'FAIL'} ({conv})")
    pw = turbostat_parse.summary(f'{d}/gl_warm_power.txt') if os.path.exists(f'{d}/gl_warm_power.txt') else {}
    g95 = np.percentile(gap, 95) if gap else float('nan')
    ok2 = bool(pw) and g95 <= 50 and all(v['w'] < PL1 for v in pw.values())
    print(f"  2 gl_warm (measurement phase) per-sample |pkg MHz − requested| ≤ 50 (95th pct {g95:.0f} MHz, "
          f"median {np.median(gap) if gap else float('nan'):.0f}) and turbostat power < {PL1:.0f} W: {'PASS' if ok2 else 'FAIL'}; "
          + ', '.join(f"pkg{k} {v['mhz']:.0f} MHz {v['w']:.1f} W" for k, v in pw.items()))
    fr = []
    for f in glob.glob(f'{d}/gl_exit_*.txt'):
        m = re.search(r'cpu_frac=([\d.]+)', open(f).read())
        if m:
            fr.append(float(m[1]))
    m = re.search(r'^CPU\(s\):\s+(\d+)', open(f'{d}/meta.txt').read(), re.M) if os.path.exists(f'{d}/meta.txt') else None
    ncpu = int(m[1]) if m else os.cpu_count()  # the node that produced the data, not this one
    print(f"  3 daemon CPU < 1% of wall: {'PASS' if fr and max(fr) < 0.01 else 'FAIL'} "
          f"(median {np.median(fr) * 100:.1f}% of one CPU = {np.median(fr) * 100 / ncpu:.2f}% of the {ncpu}-CPU node)"
          if fr else '  3 no gl_exit files')
    ok4 = BASE_RANGE[0] <= ref['d'] <= BASE_RANGE[1]
    print(f"  4 none d in {BASE_RANGE}: {'PASS' if ok4 else 'FAIL'} (d={ref['d']:.2f} [{ref['d_lo']:.2f},{ref['d_hi']:.2f}])")

    if cdir:
        print(f'-- honest single-request cost ({os.path.basename(cdir)}, default PL1, 1 thread)')
        print(subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), 'cost_stats.py'),
                              f'{cdir}/raw.txt'], capture_output=True, text=True).stdout.rstrip())
        fr = os.path.join(cdir, 'gl_final_ratios.txt')
        if os.path.exists(fr):
            for arm in ('gl_honest_cold', 'gl_honest_after_attack'):
                rs = [int(m[1]) for l in open(fr) if arm + '_r' in l for m in [re.search(r'final_ratio=(\d+)', l)] if m]
                print(f"  {arm}: daemon ratio at end of bench per round {rs}")


if __name__ == '__main__':
    main(*sys.argv[1:])
