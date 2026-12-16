#!/usr/bin/env python3
"""Fig 7 (double column) — the four-axis summary. Left: every evaluated defense on c220g1
(35 W/pkg, final matrix parts 1–3, each vs its own part's `none`): x = slowdown under the attack
load, y = residual leak = upper end of the 95 % bootstrap CI of d (log), color = defense class,
marker = developer effort; Pareto front (min slowdown, min residual d) highlighted.
Right: table with effort, backward compatibility / deployment scope, the honest K99 statement and
the single-request cost on an honest decapsulation (cost-c220g1-*, stock RAPL)."""
import glob
import os
import re

import numpy as np

from common import (CLASS, DOUBLE, INK, INK2, DATA, fmt_k99, leaks, plt, save, slowdown, stats,
                    style, used)

EFFORT_MK = {'low': 'o', 'medium': 's', 'high': 'D'}


def meta(c):
    """(class, effort, compat, short label)"""
    if c == 'none':
        return 'baseline', 'low', '—', 'no defense'
    if m := re.fullmatch(r'pin_(\d+)', c):
        return 'Class 2 (frequency)', 'low', 'node-wide, root, calib.', f'pin {int(m.group(1)) / 10:.1f} GHz'
    if m := re.fullmatch(r'prand_(\d+)_(\d+)', c):
        return ('Class 2 (frequency)', 'medium', 'node-wide, root, lib',
                f'rand {int(m.group(1)) / 10:.1f}–{int(m.group(2)) / 10:.1f} GHz')
    if c in ('gl_warm', 'gl_cold'):  # Goldilocks-style online scheduler (tools/gl_sched.c): new daemon code
        return 'Class 2 (frequency)', 'medium', 'node-wide, root', f"GL-style, {c[3:]}"
    if c == 'turbo_off':
        return 'Class 2 (frequency)', 'low', 'node-wide, root', 'turbo off'
    if c == 'pin_min':
        return 'Class 2 (frequency)', 'low', 'node-wide, root', 'pin min'
    if m := re.fullmatch(r'noise_(\d+)', c):
        return 'Class 4 (observation)', 'low', 'library', f'noise {int(m.group(1)) / 1000:g} ms'
    if c == 'chunk14':
        return 'Class 3 (scheduling)', 'medium', 'library', 'chunk ×14'
    if m := re.fullmatch(r'pipeline14x(\d+)', c):
        return 'Class 3 (scheduling)', 'medium', 'library, W cores', f'pipeline ×{m.group(1)}'
    if c == 'blind':
        return 'Class 1 (power)', 'high', 'library, SIKE-only', 'blinding'
    if c == 'validate':
        return 'Class 1 (power)', 'high', 'library, SIKE-only', 'CLN validation'
    return 'baseline', 'low', '?', c


def cost_table():
    c = sorted(glob.glob(os.path.join(DATA, 'cost-c220g1-[0-9]*', 'raw.txt')))
    if not c:
        return {}, None
    v = {}
    for line in open(c[-1]):
        p = line.split()
        if len(p) == 3:
            try:
                v.setdefault(p[0], []).append(float(p[2]))
            except ValueError:
                pass
    if 'none' not in v:
        return {}, None
    base = np.mean(v['none'])
    return {a: np.mean(x) / base * 100 - 100 for a, x in v.items()}, os.path.dirname(c[-1])


def gl_cost():
    """honest single-request cost of the Goldilocks-style daemon (cost-c220g1-gl-*): cold, after_attack."""
    c = sorted(glob.glob(os.path.join(DATA, 'cost-c220g1-gl-*', 'raw.txt')))
    if not c:
        return None, None, None
    v = {}
    for line in open(c[-1]):
        p = line.split()
        if len(p) == 3:
            v.setdefault(p[0], {})[p[1]] = float(p[2])
    ov = lambda a: np.mean([v[a][r] / v['none'][r] for r in v[a] if r in v['none']]) * 100 - 100  # noqa: E731
    return ov('gl_honest_cold'), ov('gl_honest_after_attack'), os.path.dirname(c[-1])


def pareto(pts):
    s = sorted(pts, key=lambda p: (p[0], p[1]))
    front, best = [], np.inf
    for x, y, *rest in s:
        if y < best:
            front.append((x, y))
            best = y
    return front


def main():
    style()
    parts = []
    for k in (1, 2, 3):
        c = sorted(glob.glob(os.path.join(DATA, f'matrix-c220g1-final-{k}-*')))
        if c:
            parts.append(c[-1])
    cost, cdir = cost_table()
    gl = sorted(glob.glob(os.path.join(DATA, 'matrix-c220g1-gl-*')))
    gl_cold_cost, gl_after_cost, gcdir = gl_cost()
    if gl_cold_cost is not None:  # cost column = gl_honest_cold for both rows; after-attack in the footnote
        cost['gl_warm'] = cost['gl_cold'] = gl_cold_cost
    pm_dirs = sorted(glob.glob(os.path.join(DATA, 'matrix-c220g1-pinmore-*')))[-1:]
    used(*parts, *pm_dirs, *gl[-1:], *([cdir] if cdir else []), *([gcdir] if gcdir else []))
    rows = []
    for d in parts:
        ref = stats(d, 'none')
        if d == parts[0]:
            rows.append(('none', ref, 0.0, d))
        for f in sorted(os.listdir(d)):
            if f.endswith('_f0.txt') and not f.startswith('none'):
                c = f[:-7]
                r = stats(d, c)
                if r:
                    rows.append((c, r, slowdown(r, ref), d))
    # pin 1.8 / pin min: re-measured on the second c220g1 node (matrix-c220g1-pinmore-*, 10 rounds, same
    # 35 W/pkg); these replace the final-1 points (whose CIs were widened by one outlier round each).
    pm = sorted(glob.glob(os.path.join(DATA, 'matrix-c220g1-pinmore-*')))
    if pm:
        pref = stats(pm[-1], 'none')
        for c in ('pin_18', 'pin_min'):
            r = stats(pm[-1], c)
            if r:
                rows = [x for x in rows if x[0] != c] + [(c, r, slowdown(r, pref), pm[-1])]
    if gl:  # later c220g1 node, same 35 W/pkg; slowdown vs that session's own none
        gref = stats(gl[-1], 'none')
        for c in ('gl_warm', 'gl_cold'):
            r = stats(gl[-1], c)
            if r:
                rows.append((c, r, slowdown(r, gref), gl[-1]))

    fig = plt.figure(figsize=(DOUBLE, 3.5), constrained_layout=False)
    ax = fig.add_axes([0.075, 0.25, 0.47, 0.67])
    pts = []
    def lab2(c, d):
        lab = meta(c)[3]
        return lab + '†' if ('-gl-' in d or '-pinmore-' in d) else lab

    for c, r, s, d in rows:
        cl, eff, comp, _ = meta(c)
        lab = lab2(c, d)
        y = max(r['d_hi'], 0.02)
        ax.scatter(s, y, s=34, marker=EFFORT_MK[eff], color=CLASS[cl], edgecolor='white', lw=0.6, zorder=3)
        pts.append((s, y, lab, cl, r))
    fr = pareto([p for p in pts if not leaks(p[4]) and p[2] != 'no defense'])
    fx, fy = zip(*fr)
    ax.step(list(fx) + [max(p[0] for p in pts) + 10], list(fy) + [fy[-1]], where='post', color=INK2, lw=0.8,
            ls=(0, (3, 2)), zorder=2)
    xmax = max(p[0] for p in pts)
    # leaking cluster (incl. noise 30 ms): stacked labels in a column right of it, with leader lines
    cluster = sorted([p for p in pts if p[1] > 0.45 and p[0] < 0.4 * xmax], key=lambda p: -p[1])
    xcol = max(p[0] for p in cluster) + 0.08 * xmax
    for i, (s, y, lab, cl, r) in enumerate(cluster):
        ax.annotate(lab, (s, y), xytext=(xcol, 1.8 * 0.86 ** i), fontsize=5.8, color=INK2, va='center',
                    arrowprops=dict(arrowstyle='-', color='#b8b8b8', lw=0.5, shrinkA=1, shrinkB=2, relpos=(0, 0.5)))
    left = {'pin 1.6 GHz', 'blinding', 'GL-style, cold†'}
    FAR = {'pin 1.8 GHz†': (-24, 0.066)}  # label centred above (neighbours sit left/right)
    for s, y, lab, cl, r in pts:
        if any(lab == c[2] for c in cluster):
            continue
        on = (s, y) in fr
        if lab in FAR:  # crowded spot: label in free space with a leader line
            ax.annotate(lab, (s, y), xytext=FAR[lab], fontsize=5.8, color=INK if on else INK2, va='center', ha='left',
                        fontweight='bold' if on else 'normal',
                        arrowprops=dict(arrowstyle='-', color='#b8b8b8', lw=0.5, shrinkA=1, shrinkB=3, relpos=(1, 0.5)))
            continue
        lf = lab in left
        ax.annotate(lab, (s, y), xytext=(0 if lf else 4, 4 if lf else (2 if on else -2)), textcoords='offset points',
                    fontsize=5.8, ha='center' if lf else 'left', color=INK if on else INK2,
                    fontweight='bold' if on else 'normal', va='bottom' if (on or lf) else 'top')
    ax.set_yscale('log')
    ax.set_ylim(0.03, 2.2)
    ax.set_yticks([0.05, 0.1, 0.2, 0.5, 1])
    ax.set_yticklabels(['0.05', '0.1', '0.2', '0.5', '1'])
    ax.minorticks_off()
    for kk in (30, 300, 3000):
        dd = 4.65 / np.sqrt(kk)
        ax.axhline(dd, color='#d0d0d0', lw=0.5, zorder=0)
        ax.text(ax.get_xlim()[1] if False else 1.0, dd, f' K99 ≥ {kk}', transform=ax.get_yaxis_transform(),
                fontsize=5.8, color=INK2, va='center', ha='left')
    ax.set_xlabel('slowdown under the attack load vs no defense (%)')
    ax.set_ylabel("residual leak: upper 95% bound of d")
    ax.set_title('(a) security vs. performance (c220g1, 35 W/pkg)', loc='left')
    hc = [plt.Line2D([], [], marker='o', ls='', color=v, ms=5, label=k) for k, v in CLASS.items()]
    he = [plt.Line2D([], [], marker=m, ls='', color=INK2, mfc='white', ms=4.5, label=f'{k} effort') for k, m in EFFORT_MK.items()]
    hp = [plt.Line2D([], [], color=INK2, lw=0.8, ls=(0, (3, 2)), label='Pareto front (non-leaking)')]
    ax.legend(handles=hc + he + hp, loc='upper center', bbox_to_anchor=(0.5, -0.15), fontsize=5.8, ncol=3, handletextpad=0.3, columnspacing=0.9)

    # (b) table
    tx = fig.add_axes([0.655, 0.03, 0.345, 0.89])
    tx.axis('off')
    tx.set_title('(b) scope, honest K99, single-request cost', loc='left')
    hdr = ['defense', 'scope', 'K99', 'cost¹']
    xcol = [0.0, 0.33, 0.73, 0.88]
    order = sorted(rows, key=lambda t: (list(CLASS).index(meta(t[0])[0]), t[2]))
    n = len(order)
    dy = min(0.062, 0.86 / (n + 2))
    for x, h in zip(xcol, hdr):
        tx.text(x + (0.035 if x == 0 else 0), 0.97, h, fontsize=6, fontweight='bold', va='top', transform=tx.transAxes)
    tx.plot([0, 1], [0.97 - dy * 0.95] * 2, color=INK2, lw=0.5, transform=tx.transAxes)
    for i, (c, r, s, d) in enumerate(order):
        cl, eff, comp, _ = meta(c)
        lab = lab2(c, d)
        y = 0.97 - dy * (i + 1.15)
        if i % 2 == 0:
            tx.add_patch(plt.Rectangle((-0.01, y - dy * 0.82), 1.02, dy, color='#f4f4f4', lw=0,
                                       transform=tx.transAxes, zorder=0))
        tx.scatter([0.005], [y - dy * 0.32], s=10, marker=EFFORT_MK[eff], color=CLASS[cl], transform=tx.transAxes, clip_on=False)
        k = fmt_k99(r) if c != 'none' else f"{(4.65 / r['d']) ** 2:.0f}"
        cs = cost.get(c)
        vals = [lab, comp, k, '—' if c == 'none' else (f'{cs:+.0f}%' + ('²' if c.startswith('gl_') else '') if cs is not None else 'n/a')]
        for j, (x, v) in enumerate(zip(xcol, vals)):
            tx.text(x + (0.035 if j == 0 else 0), y, v, fontsize=5.6, va='top', transform=tx.transAxes,
                    color=INK if (j != 2 or leaks(r) or c == 'none') else '#1a7f37')
    tx.text(0, 0.97 - dy * (n + 1.3), '≥ (green): not significant; bound (4.65/d_hi)² from 95% CI of d.\n'
            '† second c220g1 node (same 35 W/pkg; slowdown vs its own none).\n'
            '¹ honest Decapsulate, 1 thread, stock RAPL, vs none (10×100).\n'
            '   Pins lose turbo here (3.2 GHz → pin); capped attack load: (a).'
            + (f'\n² GL-style: daemon started fresh; left in its post-attack state\n'
               f'   (no revisits, stays at 1.6 GHz): {gl_after_cost:+.0f}%.' if gl_after_cost is not None else ''),
            fontsize=5.2, color=INK2, va='top', transform=tx.transAxes, linespacing=1.35)
    for c, r, s, d in rows:
        print(f"{c:14} slow={s:+6.1f}% d={r['d']:.2f} [{r['d_lo']:.2f},{r['d_hi']:.2f}] leaks={leaks(r)} K99 {fmt_k99(r)} "
              f"cost={cost.get(c, float('nan')):+.1f}%  ({os.path.basename(d)})")
    save(fig, 'fig7_summary')


if __name__ == '__main__':
    main()
