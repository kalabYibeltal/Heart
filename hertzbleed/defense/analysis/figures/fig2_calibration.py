#!/usr/bin/env python3
"""Fig 2 — RAPL calibration: busy MHz vs PL1 per package, c220g1 and the 3rd c220g5 node.
Shows that '45 W' is not a portable operating point (across node types AND across the two
sockets of one node). Data: rapl-pkg-calib-c220g1-* (both packages swept together) and
rapl-pkg-calib-node0-1129-1722 (c220g5: pkg0 swept, pkg1 held at 45 W)."""
import glob
import os
import re

import numpy as np

from common import (DATA, INK2, OKABE, SINGLE, plt, save, style, turbostat_parse, used)


def sweep(d):
    pts = {}
    for f in glob.glob(os.path.join(d, 'p0_*.txt')):
        m = re.search(r'p0_(\d+)\.txt$', f)
        if not m:
            continue
        pts[int(m.group(1))] = turbostat_parse.summary(f)
    return dict(sorted(pts.items()))


def main():
    style()
    g1 = sorted(glob.glob(os.path.join(DATA, 'rapl-pkg-calib-c220g1-*')))[-1]
    g5 = os.path.join(DATA, 'rapl-pkg-calib-node0-1129-1722')
    used(g1, g5)
    s1, s5 = sweep(g1), sweep(g5)

    fig, ax = plt.subplots(figsize=(SINGLE, 2.6))
    # c220g1: same PL1 on both packages
    w = np.array(list(s1))
    for pk, c, mk in ((0, OKABE[0], 'o'), (1, OKABE[5], 's')):
        ax.plot(w, [s1[x][pk]['mhz'] for x in w], marker=mk, color=c, ms=3.6, lw=1.3,
                mec='white', mew=0.5, label=f'c220g1 pkg{pk}')
    # c220g5: pkg0 swept; pkg1 held at 45 W in every step → its points sit at x = 45
    w5 = np.array(list(s5))
    ax.plot(w5, [s5[x][0]['mhz'] for x in w5], marker='D', color=OKABE[1], ms=3.4, lw=1.3,
            mec='white', mew=0.5, label='c220g5 pkg0')
    p1 = np.array([s5[x][1]['mhz'] for x in w5])
    ax.errorbar([45], [p1.mean()], yerr=[[p1.mean() - p1.min()], [p1.max() - p1.mean()]],
                fmt='^', color=OKABE[3], ms=4.5, mec='white', mew=0.5, capsize=2, lw=1,
                label='c220g5 pkg1 (fixed 45 W)')
    # min-frequency floors
    for y, txt in ((1200, 'c220g1 min 1.2 GHz'), (800, 'c220g5 min 0.8 GHz')):
        ax.axhline(y, color=INK2, lw=0.6)
        ax.text(86, y + 25, txt, ha='right', va='bottom', fontsize=6, color=INK2)
    # same SKU, same 45 W, different sockets
    a, b = s5[45][0]['mhz'], p1.mean()
    ax.annotate('', xy=(46.2, a), xytext=(46.2, b),
                arrowprops=dict(arrowstyle='<->', color=INK2, lw=0.7, shrinkA=0, shrinkB=0))
    ax.text(44.6, (a + b) / 2, f'c220g5, same SKU,\nsame 45 W:\n{b - a:.0f} MHz apart', fontsize=6,
            va='center', ha='right', color=INK2)
    ax.axvspan(20, 50, color='#f2f2f2', zorder=0, lw=0)
    ax.text(21, 2700, 'c220g1 power-limited\n(PL1 < ~50 W)', fontsize=6, color=INK2, va='top')
    ax.set_xlim(20, 87)
    ax.set_ylim(650, 2900)
    ax.set_xlabel('package PL1 (W)')
    ax.set_ylabel('busy MHz under attack load')
    ax.legend(loc='lower left', bbox_to_anchor=(0.0, 1.0), ncol=2, handlelength=1.6, borderaxespad=0.1, columnspacing=1.0)
    save(fig, 'fig2_calibration')


if __name__ == '__main__':
    main()
