#!/usr/bin/env python3
"""Fig 4 — Class 2 (frequency) trade-off, centerpiece. x = slowdown vs the same session's `none`
under the attack load, y = Cohen's d (95 % bootstrap CI over rounds; K99 scale on the right).
Pins are connected in ratio order and labelled in GHz; random ranges, turbo off, pin-to-min are
separate markers. (a) c220g1 final matrix part 1 (35 W/pkg, 10 rounds). (b) c220g5 final matrix
part 1 (45 W/pkg, 10 rounds, same design: pins f_cap−3 … f_cap+1, two random ranges, turbo off,
pin min; matrix-c220g5-final-1-*).
Shows the cliff at f_cap and that the best pin sits just under it.
Goldilocks-style online scheduler (tools/gl_sched.c): down-triangles in (a) and (b), filled = warm
(converged before measuring), hollow = cold (restarted from max turbo before every batch); from
matrix-c220g1-gl-* (35 W/pkg, msr backend, from 3.2 GHz) and matrix-c220g5-gl-* (45 W/pkg, hwp backend,
from 3.0 GHz), each a later node with 10 rounds; slowdown vs THAT session's `none`. c220g5 gl_warm comes from
matrix-c220g5-glfix-* (gl_sched busy rule fixed: ≥90% busy over the real interval, own core excluded);
the gl-* warm run ratcheted to 0.8 GHz under the old rule (C1E exit clock on lightly busy cores). """
import glob
import re

import numpy as np

from common import (CLASS, DATA, INK, INK2, SINGLE, latest, os, plt, power, save, slowdown, stats,
                    style, used)

C2 = CLASS['Class 2 (frequency)']
fmin = '1.2'


def name_to_kind(c):
    if (m := re.fullmatch(r'pin_(\d+)', c)) or ((m := re.fullmatch(r'prand_(\d+)_(\d+)', c)) and m.group(1) == m.group(2)):
        return 'pin', int(m.group(1))
    if m := re.fullmatch(r'prand_(\d+)_(\d+)', c):
        return 'rand', (int(m.group(1)), int(m.group(2)))
    return c, None


def collect(dirs):
    """[(cfg, kind, arg, r, slowdown)] for every non-none config, each vs its own dir's none."""
    out, ref_d = [], []
    for d in dirs:
        ref = stats(d, 'none')
        ref_d.append(ref)
        for f in sorted(os.listdir(d)):
            if not f.endswith('_f0.txt') or f.startswith('none'):
                continue
            c = f[:-7]
            r = stats(d, c)
            if r is None:
                continue
            k, a = name_to_kind(c)
            r['pw'] = power(d, c)
            out.append((c, k, a, r, slowdown(r, ref)))
    return out, ref_d


def eb(ax, x, r, **kw):
    ax.errorbar(x, r['d'], yerr=[[max(r['d'] - r['d_lo'], 0)], [max(r['d_hi'] - r['d'], 0)]], capsize=1.8, lw=0.8, **kw)


def panel(ax, dirs, title, fcap_ratio, xmax, ytop=1.32):
    """Points slower than the x range are drawn at its right edge (label carries the real slowdown)."""
    pts, refs = collect(dirs)
    xedge = xmax - 3
    labels = []  # (x drawn, y, text, r)
    for ref in refs:
        if ref['d'] > ytop - 0.05:  # off-scale baseline: marker at the top edge, value in the label
            ax.annotate('', xy=(0, ytop - 0.01), xytext=(0, ytop - 0.13),
                        arrowprops=dict(arrowstyle='-|>', color=INK, lw=1.0, mutation_scale=7))
            ax.plot(0, ytop - 0.13, 'o', color=INK, ms=4.5, mec='white', mew=0.5, zorder=4)
            ax.text(1.5, ytop - 0.06, f"no defense: d = {ref['d']:.2f} [{ref['d_lo']:.2f}, {ref['d_hi']:.2f}]",
                    fontsize=6, color=INK, va='center')
        else:
            eb(ax, 0, ref, fmt='o', color=INK, ms=4.5, mec='white', mew=0.5, zorder=4)
            labels.append((0, refs[0]['d'], 'no defense' + (' (2 sessions)' if len(refs) > 1 else ''), refs[0]))
    pins = sorted([p for p in pts if p[1] == 'pin'], key=lambda p: p[2])
    ax.plot([min(p[4], xedge) for p in pins], [p[3]['d'] for p in pins], color=C2, lw=1.0, alpha=0.6, zorder=2)
    for c, k, a, r, s in pins:
        safe = a <= fcap_ratio
        eb(ax, min(s, xedge), r, fmt='o', color=C2, mfc=C2 if safe else 'white', mew=1.0, ms=4.5, zorder=3)
        labels.append((min(s, xedge), r['d'], f'pin {a / 10:.1f} GHz', r))
    nedge = 0
    for c, k, a, r, s in sorted(pts, key=lambda p: p[4]):
        x = min(s, xedge)
        if s > xedge and k != 'pin':
            x = xedge - 3.5 * nedge
            nedge += 1
        far = f' (+{s:.0f}% \u2192)' if s > xedge else ''
        if k == 'rand':
            eb(ax, x, r, fmt='s', color=C2, mfc='white', mew=1.0, ms=4, zorder=3)
            labels.append((x, r['d'], f'rand {a[0] / 10:.1f}–{a[1] / 10:.1f} GHz' + far, r))
        elif k == 'turbo_off':
            eb(ax, x, r, fmt='^', color=C2, mfc='white', mew=1.0, ms=4.5, zorder=3)
            mhz = min(v['mhz'] for v in r['pw'].values()) if r.get('pw') else None
            tag = f' \u2192 {mhz / 1000:.1f} GHz' if mhz and mhz < 1000 else ''  # c220g5: cap + no_turbo collapses to 0.7 GHz
            labels.append((x, r['d'], 'turbo off' + tag + far, r))
        elif k == 'pin_min':
            eb(ax, x, r, fmt='*', color=C2, ms=7, mec='white', mew=0.4, zorder=3)
            labels.append((x, r['d'], f'pin min ({fmin} GHz)' + far, r))
    # leaking cluster (d > 0.3): stacked labels with leader lines, right of the cluster
    hi = sorted([l for l in labels if l[1] > 0.3 and l[0] < xmax * 0.5], key=lambda l: -l[1])
    xl = max(l[0] for l in hi) + xmax * 0.09
    top = ytop - 0.10 - (0.12 if any(r['d'] > ytop - 0.05 for r in refs) else 0)
    for i, (x, y, t, _) in enumerate(hi):
        ty = top - i * 0.115
        ax.annotate(t, xy=(x, y), xytext=(xl, ty), fontsize=6, color=INK2, va='center',
                    arrowprops=dict(arrowstyle='-', color='#b0b0b0', lw=0.5, shrinkA=1, shrinkB=2, relpos=(0, 0.5)))
    # closed points (d <= 0.3): label just above the CI; edge points stacked right-aligned
    edge = 0
    for x, y, t, r in labels:
        if any(t == h[2] for h in hi):
            continue
        if '\u2192' in t:
            ax.annotate(t, xy=(x, r['d_hi'] + 0.01), xytext=(xmax - 0.5, 0.36 + edge * 0.1), ha='right', va='bottom',
                        fontsize=6, color=INK2, arrowprops=dict(arrowstyle='-', color='#b0b0b0', lw=0.5, shrinkA=1, shrinkB=1, relpos=(1, 0)))
            edge += 1
        elif t.startswith('rand') and x > xmax * 0.6:
            ax.text(x, r['d_hi'] + 0.035, t, ha='center', va='bottom', fontsize=6, color=INK2)
        elif t.startswith('rand'):
            ax.text(x + xmax * 0.02, r['d'], t, ha='left', va='center', fontsize=6, color=INK2)
        else:
            ax.text(x, r['d_hi'] + 0.035, t.replace(' GHz', '').replace('pin ', '') if t[4:5].isdigit() else t,
                    ha='center', va='bottom', fontsize=6, color=INK)
    ax.set_title(title, loc='left')
    ax.set_ylabel("Cohen's d")
    ax.set_ylim(-0.02, ytop)
    ax.set_xlim(-6, xmax)
    sec = ax.secondary_yaxis('right', functions=(lambda d: d, lambda d: d))
    ks = [25, 50, 100, 300, 1000]
    sec.set_yticks([4.65 / np.sqrt(k) for k in ks])
    sec.set_yticklabels([str(k) for k in ks])
    sec.set_ylabel('K99 (measurements / bit)', color=INK2)
    sec.spines['right'].set_visible(True)
    sec.spines['right'].set_color(INK2)
    return pts, refs


def main():
    style()
    g1 = latest('matrix-c220g1-final-1-*')
    g5 = [latest('matrix-c220g5-final-1-*')]
    used(g1, *g5)
    fig, axs = plt.subplots(2, 1, figsize=(SINGLE, 4.5), sharex=False)
    global fmin
    fmin = '1.2'
    p1, _ = panel(axs[0], [g1], '(a) c220g1, 35 W/pkg, f_cap ≈ 1.9 GHz', 19, 72)
    fmin = '0.8'
    p5, _ = panel(axs[1], g5, '(b) c220g5, 45 W/pkg, f_cap ≈ 1.9 GHz', 18, 72)
    for ax, tag in ((axs[0], 'c220g1'), (axs[1], 'c220g5')):
        lty = {'c220g1': (0.26, 0.36), 'c220g5': (0.62, 0.84)}[tag]  # label heights clear of other labels
        for c, filled, lab, ty in (('gl_warm', True, 'Goldilocks-style, warm', lty[0]),
                                   ('gl_cold', False, 'Goldilocks-style, cold', lty[1])):
            # c220g5 gl_warm: the fixed-busy-rule rerun (matrix-c220g5-glfix-*) replaces the gl-* run, whose
            # warm state ratcheted to 0.8 GHz (old rule; diagnosis in data/dip-probe-c220g5-1217)
            gl = (c == 'gl_warm' and sorted(glob.glob(os.path.join(DATA, f'matrix-{tag}-glfix-*')))) or \
                sorted(glob.glob(os.path.join(DATA, f'matrix-{tag}-gl-*')))
            if not gl or not os.path.exists(os.path.join(gl[-1], f'{c}_f1.txt')):
                continue  # config not run (yet)
            used(gl[-1])
            r, gref = stats(gl[-1], c), stats(gl[-1], 'none')
            s = slowdown(r, gref)
            eb(ax, s, r, fmt='v', color=C2, mfc=C2 if filled else 'white', mew=1.0, ms=5, zorder=4)
            ax.annotate(lab, (s, r['d']), xytext=(30, ty), fontsize=6, color=INK, ha='left', va='center',
                        arrowprops=dict(arrowstyle='-', color='#b0b0b0', lw=0.5, shrinkA=1, shrinkB=3, relpos=(0, 0.5)))
            print(f"{tag} {c:14} d={r['d']:.2f} [{r['d_lo']:.2f},{r['d_hi']:.2f}] Δ={r['delta']:+.2f} "
                  f"[{r['delta_lo']:+.2f},{r['delta_hi']:+.2f}] slow={s:+.1f}% rounds={r['rounds']} ({os.path.basename(gl[-1])})")
    for ax in axs:
        ax.axvline(0, color=INK2, lw=0.5)
    axs[1].set_xlabel('slowdown of the attack-load batch vs no defense (%)')
    axs[0].set_xlabel('')
    # legend (marker semantics) once
    h = [plt.Line2D([], [], marker='o', color=C2, mfc=C2, ls='', ms=4.5, label='pinned ≤ f_cap (label: GHz)'),
         plt.Line2D([], [], marker='o', color=C2, mfc='white', ls='', ms=4.5, label='pinned > f_cap'),
         plt.Line2D([], [], marker='s', color=C2, mfc='white', ls='', ms=4, label='random range'),
         plt.Line2D([], [], marker='v', color=C2, mfc=C2, ls='', ms=5, label='Goldilocks-style (online)')]
    axs[0].legend(handles=h, loc='upper right', fontsize=6, handletextpad=0.3)
    for tag, pts in (('c220g1', p1), ('c220g5', p5)):
        for c, k, a, r, s in pts:
            print(f"{tag} {c:14} d={r['d']:.2f} [{r['d_lo']:.2f},{r['d_hi']:.2f}] Δ={r['delta']:+.2f} "
                  f"[{r['delta_lo']:+.2f},{r['delta_hi']:+.2f}] slow={s:+.1f}% rounds={r['rounds']}")
    save(fig, 'fig4_class2')


if __name__ == '__main__':
    main()
