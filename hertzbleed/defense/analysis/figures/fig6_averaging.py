#!/usr/bin/env python3
"""Fig 6 — attacker accuracy vs number of averaged measurements K (log x), c220g1 final matrix.
Configs: none, best pin (lowest-slowdown pin whose leak is not significant), noise_100000,
validate. Line = Gaussian model Φ(d·√K/2) with d from round_stats; band = same with the 95 %
bootstrap CI of d (for a non-significant config the band's upper edge is the honest worst case).
Markers = empirical bootstrap accuracy of the midpoint classifier on K-sample means (K ≤ 100,
threshold = each round's midpoint, K drawn from one round). Noise climbs back to 99 %; pin and validate stay at chance."""
import math
import os
import re

import numpy as np

from common import (INK2, SINGLE, VIBRANT, k99, latest, leaks, plt, round_stats, save, slowdown,
                    stats, style, used)


def phi(x):
    return 0.5 * (1 + np.vectorize(math.erf)(x / math.sqrt(2)))


def empirical(d, cfg, Ks, iters=100, B=3000, seed=7):
    f0 = round_stats.load(f'{d}/{cfg}_f0.txt')
    f1 = round_stats.load(f'{d}/{cfg}_f1.txt')
    n = min(len(f0), len(f1)) // iters
    r0, r1 = f0[:n * iters].reshape(n, iters), f1[:n * iters].reshape(n, iters)
    sgn = 1 if r1.mean() > r0.mean() else -1
    thr = (r0.mean(1) + r1.mean(1)) / 2  # per-round midpoint (the model's within-round setting)
    rng = np.random.default_rng(seed)
    acc = []
    for K in Ks:
        ok = 0
        for _ in range(B):
            a = rng.integers(n)
            m0 = r0[a, rng.integers(0, iters, K)].mean()
            m1 = r1[a, rng.integers(0, iters, K)].mean()
            ok += int(sgn * (m0 - thr[a]) < 0) + int(sgn * (m1 - thr[a]) > 0)
        acc.append(ok / (2 * B))
    return np.array(acc)


def best_pin(d):
    ref = stats(d, 'none')
    best = None
    for f in os.listdir(d):
        if (m := re.match(r'(pin_\d+)_f0\.txt$', f)):
            r = stats(d, m.group(1))
            if r and not leaks(r):
                s = slowdown(r, ref)
                if best is None or s < best[2]:
                    best = (m.group(1), r, s)
    return best


def main():
    style()
    p1 = latest('matrix-c220g1-final-1-*')
    dirs = [p1]
    rows = [('none', p1, 'no defense'), ]
    bp = best_pin(p1)
    if bp:
        rows.append((bp[0], p1, f'pin {int(bp[0][4:]) / 10:.1f} GHz (+{bp[2]:.0f}%)'))
    for pat, cfg, lab in (('matrix-c220g1-final-2-*', 'noise_100000', 'noise U[0,100 ms]'),
                          ('matrix-c220g1-final-3-*', 'validate', 'CLN validation')):
        try:
            d = latest(pat)
        except SystemExit:
            continue
        if os.path.exists(f'{d}/{cfg}_f0.txt'):
            ref = stats(d, 'none')
            r = stats(d, cfg)
            rows.append((cfg, d, f'{lab} (+{slowdown(r, ref):.0f}%)' if slowdown(r, ref) >= 0 else f'{lab} ({slowdown(r, ref):.0f}%)'))
            dirs.append(d)
    used(*sorted(set(dirs)))

    K = np.logspace(0, 5, 300)
    Ke = np.array([1, 2, 4, 8, 16, 32])
    fig, ax = plt.subplots(figsize=(SINGLE, 2.9))
    cols = {'none': VIBRANT[5], 'noise_100000': VIBRANT[3], 'validate': VIBRANT[0]}
    for cfg, d, lab in rows:
        r = stats(d, cfg)
        c = cols.get(cfg, VIBRANT[2])
        if leaks(r):
            ax.fill_between(K, phi(r['d_lo'] * np.sqrt(K) / 2), phi(r['d_hi'] * np.sqrt(K) / 2), color=c, alpha=0.16, lw=0)
            ax.plot(K, phi(r['d'] * np.sqrt(K) / 2), color=c, lw=1.4, label=lab)
        else:  # not significant: chance, with the worst case allowed by the d CI's upper end
            ax.fill_between(K, 0.5, phi(r['d_hi'] * np.sqrt(K) / 2), color=c, alpha=0.13, lw=0)
            ax.plot(K, phi(r['d_hi'] * np.sqrt(K) / 2), color=c, lw=0.8, ls=(0, (1, 1.5)))
            ax.plot(K, np.full_like(K, 0.5), color=c, lw=1.4, ls=(0, (4, 2)),
                    label=lab + ' — n.s.; band to 95% bound')
        ax.plot(Ke, empirical(d, cfg, Ke), ls='', marker='o', ms=3.2, color=c, mec='white', mew=0.4)
        kk = k99(r['d'])
        print(f"{cfg:14} d={r['d']:.3f} [{r['d_lo']:.3f},{r['d_hi']:.3f}] leaks={leaks(r)} "
              f"K99={kk:.0f}  K99_lower_bound={k99(r['d_hi']):.0f}")
        if leaks(r) and kk < 1e5:
            ax.plot([kk], [0.99], marker='v', color=c, ms=4.5, mec='white', mew=0.4)
            ax.text(kk, 1.004, f'K99≈{kk:.0f}', color=c, fontsize=6, ha='center', va='bottom')
    ax.axhline(0.99, color=INK2, lw=0.5)
    ax.axhline(0.5, color=INK2, lw=0.5)
    ax.text(9e4, 0.985, '99 %', fontsize=6, color=INK2, va='top', ha='right')
    ax.text(9e4, 0.495, 'chance', fontsize=6, color=INK2, va='top', ha='right')
    ax.set_xscale('log')
    ax.set_xlim(1, 1e5)
    ax.set_ylim(0.45, 1.04)
    ax.set_xlabel('measurements averaged per key-bit guess, K')
    ax.set_ylabel('attacker accuracy')
    ax.legend(loc='lower left', bbox_to_anchor=(0, 1.0), fontsize=6, handlelength=2.2, ncol=1, borderaxespad=0.1)
    save(fig, 'fig6_averaging')


if __name__ == '__main__':
    main()
