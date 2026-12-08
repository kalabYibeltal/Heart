#!/usr/bin/env python3
"""Round-level statistics for a defense matrix directory.

run_defense_matrix.sh alternates flip0/flip1 per round (ITERS samples each). Samples within
a round are correlated (the leak size itself drifts between rounds), so the per-sample SE of
Cohen's d (~sqrt(2/N)) understates the uncertainty. This script treats each (f0, f1) round
pair as one observation:

  Δ_r   = mean(f1_r) - mean(f0_r)                 per round
  Δ     = mean_r Δ_r, with a t-interval over rounds (the honest CI)
  σ_w   = pooled within-round SD
  d     = |Δ| / σ_w, CI by bootstrap over rounds (resample round pairs)
  K99   = (4.65 / d)^2, with the CI mapped through it

  round_stats.py DIR [CONFIG ...] [--iters 100] [--ref none]

With --ref, also prints the slowdown and the excess variance vs the reference config
(σ_n = sqrt(σ_w^2 - σ_w,ref^2)) for the Class 4 model d ≈ Δ / sqrt(σ0^2 + σn^2).
"""
import argparse, glob, os, re, sys
import numpy as np
from scipy import stats

DUR = re.compile(r'ALL_DURATION\s+([\d.]+)(ms|s|µs|us)\b')
SCALE = {'ms': 1.0, 's': 1000.0, 'µs': 1e-3, 'us': 1e-3}


def load(path):
    v = []
    with open(path) as f:
        for line in f:
            m = DUR.search(line)
            if m:
                v.append(float(m.group(1)) * SCALE[m.group(2)])
            elif re.fullmatch(r'\s*[\d.]+\s*', line):  # bare ms values (rapl-sweep-c220g5-1124)
                v.append(float(line))
    return np.array(v)


def analyse(d, cfg, iters, rng, nboot=5000):
    f0, f1 = load(f'{d}/{cfg}_f0.txt'), load(f'{d}/{cfg}_f1.txt')
    n = min(len(f0), len(f1)) // iters
    if n < 2:
        return None
    r0 = f0[:n * iters].reshape(n, iters)
    r1 = f1[:n * iters].reshape(n, iters)
    deltas = r1.mean(1) - r0.mean(1)
    var_w = np.concatenate([r0.var(1, ddof=1), r1.var(1, ddof=1)])

    def dstat(idx):
        return abs(deltas[idx].mean()) / np.sqrt(var_w[np.r_[idx, idx + n]].mean())

    dd = dstat(np.arange(n))
    boots = np.array([dstat(rng.integers(0, n, n)) for _ in range(nboot)])
    dlo, dhi = np.percentile(boots, [2.5, 97.5])
    se = deltas.std(ddof=1) / np.sqrt(n)
    tq = stats.t.ppf(0.975, n - 1)
    # robust check (heavy-tailed samples): per-round MEDIAN difference, t-interval over rounds
    mdel = np.median(r1, 1) - np.median(r0, 1)
    mse = mdel.std(ddof=1) / np.sqrt(n)
    return dict(cfg=cfg, rounds=n, mean0=r0.mean(), mean1=r1.mean(), delta=deltas.mean(),
                mdelta=mdel.mean(), mdelta_lo=mdel.mean() - tq * mse, mdelta_hi=mdel.mean() + tq * mse,
                kurt=float(stats.kurtosis(np.r_[(r0 - r0.mean(1, keepdims=True)).ravel(),
                                                (r1 - r1.mean(1, keepdims=True)).ravel()])),
                delta_lo=deltas.mean() - tq * se, delta_hi=deltas.mean() + tq * se,
                p=stats.ttest_1samp(deltas, 0).pvalue, sd_w=np.sqrt(var_w.mean()),
                d=dd, d_lo=dlo, d_hi=dhi, deltas=deltas)


def k99(d):
    return float('inf') if d <= 0 else (4.65 / d) ** 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dir')
    ap.add_argument('configs', nargs='*')
    ap.add_argument('--iters', type=int, default=100)
    ap.add_argument('--ref', default='none')
    a = ap.parse_args()
    cfgs = a.configs or sorted({os.path.basename(p)[:-7] for p in glob.glob(f'{a.dir}/*_f0.txt')},
                               key=lambda c: (c != a.ref, c))
    rng = np.random.default_rng(1)
    res = [r for c in cfgs if (r := analyse(a.dir, c, a.iters, rng))]
    ref = next((r for r in res if r['cfg'] == a.ref), None)
    print(f"{'config':14} {'f0/f1 ms':>15} {'Δ ms [95% CI over rounds]':>28} {'p':>7} "
          f"{'σ_w':>5} {'d [95% boot]':>18} {'K99 [range]':>17} {'slow':>6} {'σ_n':>5}")
    for r in res:
        khi = '∞' if r['d_lo'] <= 0.02 else '%.0f' % k99(r['d_lo'])
        kr = '%.0f [%.0f,%s]' % (k99(r['d']), k99(r['d_hi']), khi)
        slow = sn = ''
        if ref and r is not ref:
            slow = f"{(r['mean0'] + r['mean1']) / (ref['mean0'] + ref['mean1']) * 100 - 100:+.1f}%"
            ex = r['sd_w'] ** 2 - ref['sd_w'] ** 2
            sn = f"{np.sqrt(ex):.1f}" if ex > 0 else '~0'
        print(f"{r['cfg']:14} {r['mean0']:7.1f}/{r['mean1']:<7.1f} "
              f"{r['delta']:+6.2f} [{r['delta_lo']:+6.2f},{r['delta_hi']:+6.2f}]{'':7} {r['p']:7.4f} "
              f"{r['sd_w']:5.1f} {r['d']:5.2f} [{r['d_lo']:.2f},{r['d_hi']:.2f}] {kr:>17} {slow:>6} {sn:>5}")
    print('\nrobust check (per-round median difference, 95% t-CI over rounds; excess kurtosis of residuals):')
    for r in res:
        print(f"  {r['cfg']:14} Δmed {r['mdelta']:+6.2f} [{r['mdelta_lo']:+6.2f},{r['mdelta_hi']:+6.2f}]  kurt {r['kurt']:5.1f}")
    print('\nper-round Δ (ms):')
    for r in res:
        print(f"  {r['cfg']:14} " + ' '.join(f'{x:+6.1f}' for x in r['deltas']))
    if ref:
        print(f"\nClass 4 model check, using Δ_ref={ref['delta']:+.2f} ms and σ_ref={ref['sd_w']:.1f} ms: "
              "d_pred = |Δ_ref| / σ_w(config)")
        for r in res:
            if r is not ref:
                print(f"  {r['cfg']:14} d_meas={r['d']:.2f}  d_pred={abs(ref['delta']) / r['sd_w']:.2f}")


if __name__ == '__main__':
    sys.exit(main())
