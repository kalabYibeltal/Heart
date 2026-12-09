#!/usr/bin/env python3
"""Fig 8 (optional) — Class 3 (scheduling / work placement), the negative result, as a forest plot:
Cohen's d with 95 % bootstrap CI per config (none, chunk ×14, pipeline 14 × W over one socket's
physical cores) and the slowdown under the attack load; c220g1 final matrix part 2 (35 W/pkg).
Inset text: Phase 0.2 per-core P-state check (server parts DO have per-core domains, but RAPL is
per package, so moving work between cores does not change what the package power cap does)."""
import os
import re

import numpy as np

from common import CLASS, INK, INK2, SINGLE, latest, leaks, plt, save, slowdown, stats, style, used

C3 = CLASS['Class 3 (scheduling)']


def percore():
    d = latest('percore-c220g1-*')
    txt = open(os.path.join(d, 'percore.txt')).read()
    m = re.search(r'req=12\s+cpu4\(core\) req=32.*?\n2\s+[\d.]+\s+(\d+)\n4\s+[\d.]+\s+(\d+)', txt, re.S)
    return d, (int(m.group(1)), int(m.group(2))) if m else None


def main():
    style()
    d = latest('matrix-c220g1-final-2-*')
    pd_, pc = percore()
    used(d, pd_)
    ref = stats(d, 'none')
    rows = [('none', 'no defense', ref, 0.0)]
    for c, lab in (('chunk14', 'chunk ×14 (same core)'),):
        r = stats(d, c)
        if r:
            rows.append((c, lab, r, slowdown(r, ref)))
    for f in sorted(os.listdir(d)):
        if (m := re.match(r'(pipeline14x(\d+))_f0\.txt$', f)):
            r = stats(d, m.group(1))
            rows.append((m.group(1), f'pipeline 14 × {m.group(2)} cores', r, slowdown(r, ref)))

    fig, (ax, bx) = plt.subplots(1, 2, figsize=(SINGLE, 1.75), sharey=True,
                                 gridspec_kw=dict(width_ratios=[1.6, 1], wspace=0.08))
    y = np.arange(len(rows))[::-1]
    for yi, (c, lab, r, s) in zip(y, rows):
        col = INK if c == 'none' else C3
        ax.hlines(yi, r['d_lo'], r['d_hi'], color=col, lw=2.2, alpha=0.45)
        ax.plot(r['d'], yi, 'o', color=col, ms=5.5, mec='white', mew=0.6)
        ax.text(r['d_hi'] + 0.03, yi, 'leaks' if leaks(r) else 'n.s.', fontsize=6, va='center',
                color=INK2)
        bx.barh(yi, s, height=0.5, color=col if c != 'none' else '#cccccc')
        if c != 'none':
            bx.text(max(s, 0) + 1, yi, f'{s:+.1f}%', va='center', fontsize=6, color=INK)
        print(f"{c:14} d={r['d']:.2f} [{r['d_lo']:.2f},{r['d_hi']:.2f}] Δ={r['delta']:+.2f} "
              f"[{r['delta_lo']:+.2f},{r['delta_hi']:+.2f}] slow={s:+.1f}% leaks={leaks(r)}")
    ax.set_yticks(y)
    ax.set_yticklabels([r[1] for r in rows])
    ax.set_xlim(0, max(1.3, max(r[2]['d_hi'] for r in rows) + 0.25))
    ax.set_xlabel("Cohen's d (95% CI)")
    ax.grid(axis='y', visible=False)
    bx.set_xlabel('slowdown (%)')
    bx.set_xlim(min(0, min(r[3] for r in rows)) - 2, max(r[3] for r in rows) * 1.45 + 8)
    bx.grid(axis='y', visible=False)
    bx.tick_params(axis='y', length=0)
    if pc:
        ax.text(0.03, 0.335, f'per-core P-states exist:\n2 busy cores, 1 pkg →\n{pc[0]} / {pc[1]} MHz',
                transform=ax.transAxes, fontsize=5.2, ha='left', va='center', color=INK2,
                bbox=dict(boxstyle='round,pad=0.3', fc='#f6f6f6', ec='none'))
    save(fig, 'fig8_class3')


if __name__ == '__main__':
    main()
