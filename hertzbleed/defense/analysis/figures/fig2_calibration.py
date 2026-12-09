#!/usr/bin/env python3
"""Fig 2 — RAPL calibration: busy MHz vs PL1 per package, c220g1 and c220g5.
Shows that '45 W' is not a portable operating point (across node types, across nodes of the SAME
type, and across the two sockets of one node). Data: rapl-pkg-calib-c220g1-* and
rapl-pkg-calib-c220g5-* (both packages swept together, 85→25 W, 30 iters per point), plus the
pkg0 sweep of an earlier c220g5 node (rapl-pkg-calib-node0-1129-1722, same 30 iters; its pkg1
was held at 45 W) as a dashed line for node-to-node spread."""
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
    g5 = sorted(glob.glob(os.path.join(DATA, 'rapl-pkg-calib-c220g5-*')))[-1]
    g5b = os.path.join(DATA, 'rapl-pkg-calib-node0-1129-1722')
    used(g1, g5, g5b)
    s1, s5, s5b = sweep(g1), sweep(g5), sweep(g5b)

    fig, ax = plt.subplots(figsize=(SINGLE, 2.6))
    ax.axvspan(20, 50, color='#f2f2f2', zorder=0, lw=0)
    ax.axvspan(50, 61, color='#f9f9f9', zorder=0, lw=0)
    # both node types: same PL1 on both packages
    for s, node, styles in ((s1, 'c220g1', ((0, OKABE[0], 'o'), (1, OKABE[5], 's'))),
                            (s5, 'c220g5', ((0, OKABE[1], 'D'), (1, OKABE[3], '^')))):
        w = np.array(list(s))
        for pk, c, mk in styles:
            ax.plot(w, [s[x][pk]['mhz'] for x in w], marker=mk, color=c, ms=3.6, lw=1.3,
                    mec='white', mew=0.5, label=f'{node} pkg{pk}')
    # earlier c220g5 node, pkg0 (same SKU, different machine)
    wb = np.array(list(s5b))
    ax.plot(wb, [s5b[x][0]['mhz'] for x in wb], ls='--', color=OKABE[1], lw=1.0, alpha=0.7,
            marker='D', ms=2.6, mfc='white', mec=OKABE[1], mew=0.7, label='c220g5 pkg0, other node')
    # min-frequency floors
    for y, txt in ((1200, 'c220g1 min 1.2 GHz'), (800, 'c220g5 min 0.8 GHz')):
        ax.axhline(y, color=INK2, lw=0.6)
        ax.text(86, y + 25, txt, ha='right', va='bottom', fontsize=6, color=INK2)
    # same SKU, same 45 W: two sockets of one node, and another node
    a, b, c = s5[45][0]['mhz'], s5[45][1]['mhz'], s5b[45][0]['mhz']
    ax.annotate('', xy=(46.2, c), xytext=(46.2, b),
                arrowprops=dict(arrowstyle='<->', color=INK2, lw=0.7, shrinkA=0, shrinkB=0))
    ax.text(63, 1700, f'c220g5 at 45 W (\u2195):\nsockets {b - a:.0f} MHz,\nnodes {a - c:.0f} MHz apart',
            fontsize=6, va='center', ha='left', color=INK2)
    ax.text(21, 2840, 'both power-limited\n(PL1 < ~50 W)', fontsize=6, color=INK2, va='top')
    ax.text(50.5, 300, 'c220g5\nonly', fontsize=6, color=INK2, va='bottom')
    ax.set_xlim(20, 87)
    ax.set_ylim(250, 2900)
    ax.set_xlabel('package PL1 (W)')
    ax.set_ylabel('busy MHz under attack load')
    ax.legend(loc='lower left', bbox_to_anchor=(0.0, 1.0), ncol=2, handlelength=1.6, borderaxespad=0.1, columnspacing=1.0)
    save(fig, 'fig2_calibration')


if __name__ == '__main__':
    main()
