#!/usr/bin/env python3
"""Fig 9 — Class 1 (power-side) defenses: security and cost.
(a) Cohen's d (95 % bootstrap CI over rounds) under the attack load for no defense, scalar/point
    blinding, randomized projective coordinates (HB_PROJRAND) and CIRCL's CLN validation, with the
    attack-load slowdown printed next to each point. matrix-<node>-class1-* (10 rounds, PL1 cap).
(b) Single-request cost on an honest SIKEp751 Decapsulate at stock RAPL (cost-<node>-class1-*,
    10 × 100 decaps, 95 % CI over rounds), plus the 2-share MASKING estimate (masking-<node>-*,
    hatched, a lower bound: ladder+isogeny masked, decaps otherwise unchanged).
Every node that has the three dirs is drawn: c220g1 filled circles, c220g5 hollow diamonds.
Message: blinding and validation close the channel; randomized projective coordinates do NOT
(λ·0 = 0 keeps the planted zero); masking would cost several × the decapsulation."""
import glob
import json
import os

import numpy as np
from scipy import stats as sstats

from common import (CLASS, DATA, INK, INK2, SINGLE, leaks, plt, save, slowdown, stats, style, used)

C1 = CLASS['Class 1 (power)']
ARMS = [('none', 'no defense'), ('blind', 'blinding'), ('projrand', 'rand. proj. coords'),
        ('validate', 'CLN validation')]
NODES = [('c220g1', dict(marker='o', mfc=None, ms=4.6)), ('c220g5', dict(marker='D', mfc='white', ms=3.8))]


def newest(pattern):
    c = sorted(glob.glob(os.path.join(DATA, pattern)))
    return c[-1] if c else None


def cost(d):
    """{arm: (mean overhead %, lo, hi)} paired by round vs none, and none's mean ms."""
    v = {}
    for line in open(os.path.join(d, 'raw.txt')):
        p = line.split()
        if len(p) == 3:
            try:
                v.setdefault(p[0], {})[int(p[1])] = float(p[2]) / 1e6
            except ValueError:
                pass
    base = v['none']
    out = {}
    for a, x in v.items():
        rs = sorted(set(x) & set(base))
        r = np.array([x[k] / base[k] for k in rs]) * 100 - 100
        h = sstats.t.ppf(0.975, len(r) - 1) * r.std(ddof=1) / np.sqrt(len(r))
        out[a] = (r.mean(), r.mean() - h, r.mean() + h)
    return out, np.mean(list(base.values()))


def main():
    style()
    nodes = []
    for n, mk in NODES:
        m, c, k = newest(f'matrix-{n}-class1-*'), newest(f'cost-{n}-class1-*'), newest(f'masking-{n}-*')
        if m and c and k and os.path.exists(os.path.join(k, 'estimate.json')):
            used(m, c, k)
            nodes.append((n, mk, m, c, k))
    if not nodes:
        raise SystemExit('no complete class1 data (matrix-/cost-<node>-class1-*, masking-<node>-*)')

    fig, axs = plt.subplots(2, 1, figsize=(SINGLE, 3.7), gridspec_kw=dict(height_ratios=[1, 1.05]))
    off = np.linspace(-0.13, 0.13, len(nodes)) if len(nodes) > 1 else [0.0]

    # (a) leak
    ax = axs[0]
    for (n, mk, m, c, k), dy in zip(nodes, off):
        ref = stats(m, 'none')
        for i, (a, lab) in enumerate(ARMS):
            r = stats(m, a)
            y = i + dy
            col = INK if a == 'none' else C1
            ax.errorbar(r['d'], y, xerr=[[max(r['d'] - r['d_lo'], 0)], [max(r['d_hi'] - r['d'], 0)]], fmt=mk['marker'],
                        color=col, mfc=mk['mfc'] or col, mec=col, ms=mk['ms'], mew=0.9, capsize=1.8, lw=0.8, zorder=3)
            txt = 'leaks' if leaks(r) else 'n.s.'
            if a != 'none':
                sl = slowdown(r, ref)
                # validation rejects the attack ciphertexts early, so under the attack load it is FASTER
                txt += f', {sl:+.0f}%' if sl > -5 else f', {sl:+.0f}% (rejects)'
            ax.text(r['d_hi'] + 0.04, y, txt, fontsize=5.8, color=INK2, va='center')
            print(f"{n} {a:9} d={r['d']:.2f} [{r['d_lo']:.2f},{r['d_hi']:.2f}] Δ={r['delta']:+.2f} "
                  f"[{r['delta_lo']:+.2f},{r['delta_hi']:+.2f}] slow={slowdown(r, ref):+.1f}% leaks={leaks(r)}")
    ax.set_yticks(range(len(ARMS)))
    ax.set_yticklabels([l for _, l in ARMS])
    ax.invert_yaxis()
    ax.set_xlim(-0.03, max(1.45, ax.get_xlim()[1] + 0.3))
    ax.set_xlabel("Cohen's d, attack load (95% CI)")
    ax.set_title('(a) leak; text: verdict, attack-load slowdown', loc='left', fontsize=7)
    ax.grid(axis='y', visible=False)
    if len(nodes) > 1:
        h = [plt.Line2D([], [], color=INK2, ls='', marker=mk['marker'], mfc=mk['mfc'] or INK2, ms=mk['ms'], label=n)
             for n, mk, *_ in nodes]
        ax.legend(handles=h, loc='lower right', fontsize=6)
    else:
        ax.text(0.99, 0.04, nodes[0][0], transform=ax.transAxes, ha='right', va='bottom', fontsize=6, color=INK2)

    # (b) single-request cost
    ax = axs[1]
    cats = [('blind', 'blinding'), ('projrand', 'rand. proj. coords'), ('validate', 'CLN validation'),
            ('masked', '2-share masking')]
    for (n, mk, m, c, k), dy in zip(nodes, off):
        ov, base_ms = cost(c)
        est = json.load(open(os.path.join(k, 'estimate.json')))
        der = est['parts']['derive_b']
        mask_pct = (der['masked_ns'] - der['plain_ns']) / 1e6 / base_ms * 100
        hgt = 0.8 / len(nodes)
        for i, (a, lab) in enumerate(cats):
            y = i + dy
            if a == 'masked':
                ax.barh(y, mask_pct, height=hgt * 0.9, color='white', edgecolor=C1, hatch='////', lw=0.8)
                ax.text(mask_pct + 6, y, f'≥ +{mask_pct:.0f}%', va='center', fontsize=6, color=INK)
                print(f"{n} masked est: derive_b ×{der['ratio']:.2f}, decaps ≥ +{mask_pct:.0f}% "
                      f"(none {base_ms:.1f} ms/decaps; mul ×{est['op_ratio']['mul']:.2f}, sqr ×{est['op_ratio']['sqr']:.2f})")
                continue
            mu, lo, hi = ov[a]
            ax.barh(y, mu, height=hgt * 0.9, color=C1, alpha=0.85 if mk['mfc'] is None else 0.45, lw=0)
            ax.errorbar(mu, y, xerr=[[mu - lo], [hi - mu]], fmt='none', ecolor=INK, capsize=1.8, lw=0.8)
            ax.text(max(hi, 0) + 6, y, f'{mu:+.1f}%', va='center', fontsize=6, color=INK)
            print(f"{n} cost {a:9} {mu:+.1f}% [{lo:+.1f},{hi:+.1f}]")
    ax.axvline(0, color=INK2, lw=0.6)
    ax.set_yticks(range(len(cats)))
    ax.set_yticklabels([l for _, l in cats])
    ax.invert_yaxis()
    ax.set_xlim(min(-5, ax.get_xlim()[0]), ax.get_xlim()[1] * 1.25)
    ax.set_xlabel('overhead, honest Decapsulate (%)')
    ax.set_title('(b) cost; hatched: estimate, lower bound', loc='left', fontsize=7)
    ax.grid(axis='y', visible=False)
    save(fig, 'fig9_class1')


if __name__ == '__main__':
    main()
