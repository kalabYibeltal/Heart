#!/usr/bin/env python3
"""Fig 3 — timescales. (a) CDF of software P-state switch latency: c220g5 HWP_REQUEST vs
c220g1 IA32_PERF_CTL (8 pairs × 50 trials each, all pairs pooled; pstate-latency-c220g{1,5}-*), with the 14-way ladder-chunk duration and the measured
DVFS reaction τ90 marked. (b) DVFS step response to a DATA-only power step (dvfs_tau: same
instructions, zero vs random operands) at 35 W and 30 W PL1, normalized 0 → 1, log time.
Message: P-state writes take ~0.03–0.5 ms, DVFS integrates power over tens of ms, a ladder chunk
is a few hundred µs → per-chunk frequency scheduling cannot track or hide anything."""
import glob
import os
import re

import numpy as np
import pandas as pd

from common import DATA, INK2, SINGLE, VIBRANT, latest, plt, save, style, used, sys, ROOT

sys.path.insert(0, os.path.join(ROOT, 'defense', 'analysis'))
import dvfs_tau_stats  # noqa: E402


def lat(d):
    v = []
    for f in glob.glob(os.path.join(d, 'lat_*.csv')):
        x = pd.read_csv(f)
        v.append(x.latency_us[x.latency_us > 0].to_numpy())
    return np.sort(np.concatenate(v))


def chunk_us():
    """14-way chunk of the p751 B ladder at f_cap (1.9 GHz), from the cost dir's Go bench of the
    reference ladder (single thread, stock RAPL → 3.2 GHz turbo on c220g1). None if absent."""
    c = sorted(glob.glob(os.path.join(DATA, 'cost-c220g1-[0-9]*', 'ladder_bench.txt')))
    if not c:
        return None, None
    ns = [float(m.group(1)) for line in open(c[-1])
          if (m := re.match(r'BenchmarkLadderDefenses/ref\S*\s+\d+\s+([\d.]+) ns/op', line))]
    if not ns:
        return None, None
    return np.median(ns) * 3.2 / 1.9 / 14 / 1e3, os.path.dirname(c[-1])


def step(d):
    f = dvfs_tau_stats.load(d)
    f = f[f.mhz > 0]
    out = {}
    for dr, g in f.groupby('dir'):
        curves = []
        for cpu, h in g.groupby('rec_cpu'):
            m = h.groupby(['t_us', 'width_us']).mhz.mean().reset_index().sort_values('t_us')
            old = m[m.t_us < 0].mhz.mean()
            new = m[m.t_us >= m.t_us.max() / 2].mhz.mean()
            post = m[m.t_us >= 0]
            curves.append(((post.t_us + post.width_us / 2).to_numpy(float), ((post.mhz - old) / (new - old)).to_numpy()))
        t = curves[0][0]
        out[dr] = (t, np.mean([c[1] for c in curves], axis=0))
    return out


def main():
    style()
    l1, l5 = latest('pstate-latency-c220g1-*'), latest('pstate-latency-c220g5-*')
    tau = latest('dvfs-tau-c220g1-*')
    used(l1, l5, tau)
    ch, chd = chunk_us()
    if chd:
        used(chd)
    t35 = dvfs_tau_stats.analyse(os.path.join(tau, 'pl1_35'))
    tau90 = np.median(t35.tau90) / 1e3  # µs → ms... keep µs below
    tau90_us = np.median(t35.tau90)

    fig, axs = plt.subplots(2, 1, figsize=(SINGLE, 3.9), gridspec_kw=dict(height_ratios=[1, 1.15]))

    ax = axs[0]
    for v, c, lab in ((lat(l5), VIBRANT[1], 'c220g5 HWP_REQUEST'), (lat(l1), VIBRANT[0], 'c220g1 PERF_CTL')):
        ax.step(v, np.arange(1, len(v) + 1) / len(v), where='post', color=c, lw=1.4,
                label=f'{lab}\n(n={len(v)}, median {np.median(v):.0f} µs)')
    marks = [(tau90_us, f'DVFS τ90\n{tau90:.0f} ms', VIBRANT[3])]
    if ch:
        marks.insert(0, (ch, f'ladder chunk\n≈{ch:.0f} µs', VIBRANT[2]))
    for x, txt, c in marks:
        ax.axvline(x, color=c, lw=1.1, ls=(0, (4, 2)))
        ax.text(x * 1.12, 0.06, txt, color=INK2, fontsize=6, va='bottom')
    ax.set_xscale('log')
    ax.set_xlim(10, 2e5)
    ax.set_ylim(0, 1.02)
    ax.set_xlabel('time (µs)')
    ax.set_ylabel('CDF of switch latency')
    ax.set_title('(a) software P-state switch latency', loc='left')
    ax.legend(loc='upper left', bbox_to_anchor=(0.42, 1.0), fontsize=6, handlelength=1.4, labelspacing=0.6)

    ax = axs[1]
    for pl, ls in (('35', '-'), ('30', (0, (3, 1.5)))):
        s = step(os.path.join(tau, f'pl1_{pl}'))
        for dr, c, lab in (('up', VIBRANT[3], 'zeros → random data (f falls)'),
                           ('down', VIBRANT[4], 'random → zeros (f rises)')):
            t, y = s[dr]
            ax.plot(t / 1e3, y, color=c, ls=ls, lw=1.2, label=f'{pl} W: {lab}')
    ax.axhline(0.9, color=INK2, lw=0.5)
    ax.axhline(0, color=INK2, lw=0.5)
    ax.axhline(1, color=INK2, lw=0.5)
    ax.text(2800, 0.88, '90% of the step', fontsize=6, color=INK2, va='top', ha='right')
    ax.set_xscale('log')
    ax.set_xlim(0.05, 3000)
    ax.set_ylim(-0.08, 1.3)
    ax.set_xlabel('time after the data switch (ms)')
    ax.set_ylabel('fraction of frequency step')
    st = t35.groupby('dir').step.mean()
    ax.set_title(f'(b) DVFS reaction to a data-only step (Δf ≈ {abs(st).mean():.0f} MHz)', loc='left')
    ax.legend(loc='upper left', fontsize=5.8, handlelength=2.0, ncol=1, borderaxespad=0.1)

    print(t35.to_string())
    print(f'chunk_us={ch}  tau90_ms={tau90:.1f}')
    save(fig, 'fig3_timescales')


if __name__ == '__main__':
    main()
