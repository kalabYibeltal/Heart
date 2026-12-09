#!/usr/bin/env python3
"""Fig 1 (double column) — operating regime: busy MHz, leak Δ% and Cohen's d vs package PL1.
c220g1: `none`, 12 PL1 points × 6 rounds × 100 iters × flip0/1, round-robin (regime-c220g1-*).
c220g5 overlay: rapl-sweep-c220g5-1124 (35/45/60 W, 3 rounds × 40 iters).
Shows the leak window: no leak while the package is not power-limited; on c220g1 the leak persists
down to 22 W (RAPL clock-modulates below the 1.2 GHz floor), unlike c220g5 at 35 W."""
import re

import numpy as np

from common import (DOUBLE, INK2, OKABE, k99, latest, os, plt, save, stats, style,
                    turbostat_parse, used, DATA)

STOCK_X = 61  # where the stock (85 W) point is drawn, beyond an axis break
X60 = 56.8      # c220g5's 60 W point, also beyond the break (c220g1 has none)


def pts(d, iters):
    ws = sorted({int(m.group(1)) for f in os.listdir(d) if (m := re.match(r'W(\d+)_f0\.txt$', f))})
    res = {}
    for w in ws:
        r = stats(d, f'W{w}', iters)
        p = os.path.join(d, f'W{w}_power.txt')
        r['pw'] = turbostat_parse.summary(p) if os.path.exists(p) else {}
        r['dpct'] = r['delta'] / r['mean0'] * 100
        r['dpct_lo'] = r['delta_lo'] / r['mean0'] * 100
        r['dpct_hi'] = r['delta_hi'] / r['mean0'] * 100
        res[w] = r
    return res


def xpos(w):
    return STOCK_X if w >= 80 else (X60 if w == 60 else w)


def axis_break(ax):
    for x in (53.6, 54.2):
        ax.plot([x - 0.25, x + 0.25], [-0.03, 0.03], transform=ax.get_xaxis_transform(),
                color=INK2, lw=0.7, clip_on=False)


def xaxis(ax):
    ticks = [22, 28, 34, 40, 46, 52, X60, STOCK_X]
    ax.set_xticks(ticks)
    ax.set_xticklabels([str(t) for t in ticks[:-2]] + ['60', '85\nstock'])
    ax.set_xlim(20, STOCK_X + 1.5)
    ax.set_xlabel('package PL1 (W)')
    axis_break(ax)


def main():
    style()
    g1 = latest('regime-c220g1-*')
    g5 = os.path.join(DATA, 'rapl-sweep-c220g5-1124')
    used(g1, g5)
    a, b = pts(g1, 100), pts(g5, 40)
    W = np.array(sorted(a))
    X = np.array([xpos(w) for w in W])
    c1, c5 = OKABE[0], OKABE[1]

    fig, axs = plt.subplots(1, 3, figsize=(DOUBLE, 2.25), gridspec_kw=dict(width_ratios=[1, 1, 1.1]))

    # (a) frequency: band between the two packages + their mean
    ax = axs[0]
    f0 = np.array([a[w]['pw'][0]['mhz'] for w in W])
    f1 = np.array([a[w]['pw'][1]['mhz'] for w in W])
    ax.fill_between(X, np.minimum(f0, f1), np.maximum(f0, f1), color=c1, alpha=0.25, lw=0)
    ax.plot(X, (f0 + f1) / 2, color=c1, marker='o', ms=3, mec='white', mew=0.5, label='c220g1 mean')
    ax.fill_between([], [], color=c1, alpha=0.25, lw=0, label='pkg0–pkg1 range')
    ax.legend(loc='center right', bbox_to_anchor=(1.0, 0.40))
    ax.axhline(1200, color=INK2, lw=0.6)
    ax.text(51, 1215, 'min P-state 1.2 GHz', fontsize=6, color=INK2, ha='right', va='bottom')
    i22 = list(W).index(22)
    ax.annotate('clock modulation\nbelow min P-state', xy=(22, f0[i22]), xytext=(25.5, 900),
                fontsize=6, color=INK2, arrowprops=dict(arrowstyle='-', color=INK2, lw=0.5))
    ax.axvspan(48, 50.5, color='#eeeeee', lw=0, zorder=0)
    ax.text(47.6, 2010, 'cap starts\nto bind', fontsize=6, color=INK2, ha='right', va='top')
    ax.set_ylim(800, 2750)
    ax.set_ylabel('busy frequency (MHz)')
    ax.set_title('(a) attack-load frequency', loc='left')
    xaxis(ax)

    # (b) Δ% with 95 % CI over rounds
    ax = axs[1]
    dp = np.array([a[w]['dpct'] for w in W])
    lo = np.array([a[w]['dpct_lo'] for w in W])
    hi = np.array([a[w]['dpct_hi'] for w in W])
    ax.fill_between(X, lo, hi, color=c1, alpha=0.2, lw=0)
    ax.plot(X, dp, color=c1, lw=1.2, marker='o', ms=3, mec='white', mew=0.5, label='c220g1')
    W5 = np.array(sorted(b))
    ax.errorbar([xpos(w) for w in W5], [b[w]['dpct'] for w in W5],
                yerr=[[b[w]['dpct'] - b[w]['dpct_lo'] for w in W5], [b[w]['dpct_hi'] - b[w]['dpct'] for w in W5]],
                fmt='D', color=c5, mfc='white', mew=1, ms=4, capsize=2, lw=0.9, label='c220g5')
    ax.axhline(0, color=INK2, lw=0.6)
    ax.set_ylabel('timing gap flip1 − flip0 (%)')
    ax.set_title('(b) leak Δ, 95% CI over rounds', loc='left')
    ax.legend(loc='lower left')
    xaxis(ax)

    # (c) d as lollipops with bootstrap CI + K99 guides
    ax = axs[2]
    for w, x in zip(W, X):
        r = a[w]
        ax.vlines(x, 0, r['d'], color=c1, lw=1.6, alpha=0.35)
        ax.errorbar(x, r['d'], yerr=[[r['d'] - r['d_lo']], [r['d_hi'] - r['d']]], fmt='o', color=c1,
                    ms=4, mec='white', mew=0.5, capsize=1.8, lw=0.8)
    for w in W5:
        r = b[w]
        ax.errorbar(xpos(w) + 0.8, r['d'], yerr=[[r['d'] - r['d_lo']], [r['d_hi'] - r['d']]], fmt='D',
                    color=c5, mfc='white', mew=1, ms=4, capsize=1.8, lw=0.8)
    for kk in (25, 100, 1000):
        dd = 4.65 / np.sqrt(kk)
        ax.axhline(dd, color=INK2, lw=0.5, zorder=0)

    ax.set_ylim(0, 1.45)
    sec = ax.secondary_yaxis('right', functions=(lambda d: d, lambda d: d))  # same quantity, K99 = (4.65/d)²
    sec.set_yticks([4.65 / np.sqrt(k) for k in (25, 100, 1000)])
    sec.set_yticklabels(['25', '100', '1000'])
    sec.set_ylabel('K99 (measurements / bit)', color=INK2)
    sec.spines['right'].set_visible(True)
    ax.set_ylabel("Cohen's d per measurement")
    ax.set_title("(c) Cohen's d, 95% bootstrap CI", loc='left')
    xaxis(ax)

    for w in W:
        r = a[w]
        print(f"W{w}: {r['dpct']:+.2f}% [{r['dpct_lo']:+.2f},{r['dpct_hi']:+.2f}] d={r['d']:.2f} "
              f"[{r['d_lo']:.2f},{r['d_hi']:.2f}] K99={k99(r['d']):.0f} "
              f"MHz {r['pw'][0]['mhz']:.0f}/{r['pw'][1]['mhz']:.0f}")
    for w in W5:
        r = b[w]
        print(f"c220g5 W{w}: {r['dpct']:+.2f}% d={r['d']:.2f} [{r['d_lo']:.2f},{r['d_hi']:.2f}]")
    save(fig, 'fig1_regime')


if __name__ == '__main__':
    main()
