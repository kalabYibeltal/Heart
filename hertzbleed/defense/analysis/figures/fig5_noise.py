#!/usr/bin/env python3
"""Fig 5 — Class 4 noise injection (busy-spin U[0, N µs] after every ladder), small multiples
sharing a log noise axis: (a) per-sample spread σ_w, (b) Cohen's d with the model
d = |Δ0| / sqrt(σ0² + σn²) (σn = k·N fitted to the excess variance), (c) slowdown.
c220g1: matrix-c220g1-final-2-* (35 W/pkg, 10 rounds) plus the 40–90 ms points from
matrix-c220g1-noise-* (same setting, separate run with its own `none`). c220g5 (45 W/pkg, 10 rounds) as hollow
markers: matrix-c220g5-final-2-* plus the 40–90 ms points from matrix-c220g5-noise-12* (45 W/pkg, 10 rounds,
own `none`; the older matrix-c220g5-noise-1129-* dirs are a different node/PL1 and are NOT read). Override the c220g1 dir with FIG5_DIR=... for testing.
Single-hue sequential ramp (noise magnitude is ordered); one hue for every panel."""
import glob
import os
import re

import numpy as np

from common import DATA, INK, INK2, SINGLE, latest, plt, save, slowdown, stats, style, used

RAMP = ['#cbc3f5', '#a594ec', '#7f66e0', '#5a3fcc', '#3b2496']  # light → dark violet (none → max)


def series(d, extra=()):
    """noise points of d plus those of each extra dir (a separate run with its own `none`);
    slowdown is always taken against the `none` of the run the point came from."""
    ref = stats(d, 'none')
    out = [(0, ref, 0.0)]
    for dd in (d, *extra):
        rr = ref if dd == d else stats(dd, 'none')
        for f in os.listdir(dd):
            if (m := re.match(r'noise_(\d+)_f0\.txt$', f)):
                if os.path.exists(os.path.join(dd, f'noise_{m.group(1)}_f1.txt')):
                    r = stats(dd, f'noise_{m.group(1)}')
                    if r:
                        out.append((int(m.group(1)), r, slowdown(r, rr)))
    return sorted(out, key=lambda x: x[0]), ref


def main():
    style()
    g1 = os.environ.get('FIG5_DIR') or latest('matrix-c220g1-final-2-*')
    g5 = latest('matrix-c220g5-final-2-*')
    # extra noise points 40–90 ms (c220g1, 35 W/pkg, 10 rounds, own `none`)
    gx = [] if os.environ.get('FIG5_DIR') else sorted(glob.glob(os.path.join(DATA, 'matrix-c220g1-noise-*')))
    g5x = [] if os.environ.get('FIG5_DIR') else sorted(glob.glob(os.path.join(DATA, 'matrix-c220g5-noise-12[0-9][0-9]')))
    used(g1, *gx, g5, *g5x)
    s1, ref1 = series(g1, gx)
    s5, ref5 = series(g5, g5x)
    X0 = 300  # where `none` is drawn on the log axis (µs)

    def xs(s):
        return np.array([X0 if n == 0 else n for n, _, _ in s], float)

    fig, axs = plt.subplots(3, 1, figsize=(SINGLE, 3.9), sharex=True,
                            gridspec_kw=dict(height_ratios=[1, 1.35, 0.9]))
    cols = RAMP[:len(s1)] if len(s1) <= len(RAMP) else plt.cm.Purples(np.linspace(0.3, 0.95, len(s1)))

    # (a) σ_w
    ax = axs[0]
    ax.plot(xs(s1), [r['sd_w'] for _, r, _ in s1], color=INK2, lw=0.7, zorder=1)
    ax.scatter(xs(s1), [r['sd_w'] for _, r, _ in s1], c=cols, s=26, edgecolor=INK, lw=0.5, zorder=3, label='c220g1')
    ax.scatter(xs(s5), [r['sd_w'] for _, r, _ in s5], facecolor='white', edgecolor=INK2, marker='D', s=16, lw=0.8,
               zorder=2, label='c220g5')
    ax.set_yscale('log')
    ax.set_ylabel('σ per sample (ms)')
    ax.set_title('(a) per-sample spread σ_w', loc='left')
    from matplotlib.ticker import FixedLocator, NullLocator, ScalarFormatter
    ax.yaxis.set_major_locator(FixedLocator([10, 20, 50, 100, 200]))
    ax.yaxis.set_major_formatter(ScalarFormatter())
    ax.yaxis.set_minor_locator(NullLocator())
    ax.legend(loc='upper left', fontsize=6, handletextpad=0.2)

    # (b) d with CIs + model
    ax = axs[1]
    for (n, r, _), x, c in zip(s1, xs(s1), cols):
        ax.errorbar(x, r['d'], yerr=[[r['d'] - r['d_lo']], [r['d_hi'] - r['d']]], fmt='o', color=INK,
                    mfc=c, ms=5.2, mew=0.5, capsize=2, lw=0.8, zorder=3)
    for (n, r, _), x in zip(s5, xs(s5)):
        ax.errorbar(x * 1.12, r['d'], yerr=[[r['d'] - r['d_lo']], [r['d_hi'] - r['d']]], fmt='D', color=INK2,
                    mfc='white', ms=3.6, mew=0.8, capsize=1.5, lw=0.7, zorder=2)
    # model: σn(N) = k·N from excess variance (least squares through 0), d = |Δ0| / sqrt(σ0² + σn²)
    N = np.array([n for n, _, _ in s1[1:]], float)
    ex = np.array([max(r['sd_w'] ** 2 - ref1['sd_w'] ** 2, 0) for _, r, _ in s1[1:]])
    k = np.sqrt((N ** 2 * ex).sum() / (N ** 4).sum()) if len(N) else 0
    grid = np.logspace(np.log10(500), np.log10(2e5), 200)
    dm = abs(ref1['delta']) / np.sqrt(ref1['sd_w'] ** 2 + (k * grid) ** 2)
    ax.plot(grid, dm, color=RAMP[3], lw=1.1, ls=(0, (4, 2)), zorder=1,
            label=f'model d = |Δ₀| / √(σ₀² + σₙ²), σₙ = {k * 1000:.2f}·N')
    ax.axhline(ref1['d'], color=INK2, lw=0.5)
    ax.set_ylabel("Cohen's d")
    ax.set_ylim(-0.05, max(1.3, max(r['d_hi'] for _, r, _ in s1 + s5) + 0.1))
    ax.set_title("(b) Cohen's d, 95% bootstrap CI over rounds", loc='left')
    ax.legend(loc='lower left', fontsize=6, handlelength=2)

    # (c) slowdown
    ax = axs[2]
    LAB = {1000, 10000, 30000, 100000}  # label a subset; 30–100 ms is dense on the log axis
    for (n, r, sl), x, c in zip(s1, xs(s1), cols):
        ax.vlines(x, 0, sl, color=c, lw=5 if n < 30000 else 3)
        if n == max(LAB):  # right of the last bar: the c220g5 diamonds sit above-left of it
            ax.text(x * 1.1, sl, f'+{sl:.0f}%', ha='left', va='center', fontsize=6, color=INK)
        elif n in LAB:
            ax.text(x / 1.08, sl + 3, f'+{sl:.0f}%', ha='right', va='bottom', fontsize=6, color=INK)
    for (n, r, sl), x in zip(s5, xs(s5)):
        if n:
            ax.scatter(x * 1.12, sl, facecolor='white', edgecolor=INK2, marker='D', s=16, lw=0.8, zorder=3)
        if n in LAB and n != 30000:  # 30 ms label would sit on the 40 ms diamond
            ax.text(x * 1.22, sl, f'+{sl:.0f}%', ha='left', va='center', fontsize=6, color=INK2)
    ax.set_ylabel('slowdown (%)')
    ax.set_ylim(0, max(sl for _, _, sl in s1 + s5) * 1.25 + 5)
    ax.set_xscale('log')
    ticks = [X0] + [n for n, _, _ in s1[1:]]
    ax.set_xticks(ticks)
    ax.set_xticklabels(['none'] + [f'{n / 1000:g}' if n in LAB or n == 50000 else '' for n in ticks[1:]])
    ax.minorticks_off()
    ax.set_xlim(X0 / 1.8, 2.2e5)
    ax.set_xlabel('noise per ladder, U[0, N] with N (ms)')
    ax.set_title('(c) slowdown under the attack load', loc='left')
    for n, r, sl in s1:
        print(f"noise {n:>6}: sd_w={r['sd_w']:.1f} d={r['d']:.2f} [{r['d_lo']:.2f},{r['d_hi']:.2f}] "
              f"Δ={r['delta']:+.2f} [{r['delta_lo']:+.2f},{r['delta_hi']:+.2f}] slow={sl:+.1f}%")
    for n, r, sl in s5:
        print(f"c220g5 noise {n:>6}: sd_w={r['sd_w']:.1f} d={r['d']:.2f} [{r['d_lo']:.2f},{r['d_hi']:.2f}] slow={sl:+.1f}%")
    print(f'model k={k:.5f} ms per µs of N')
    save(fig, 'fig5_noise')


if __name__ == '__main__':
    main()
