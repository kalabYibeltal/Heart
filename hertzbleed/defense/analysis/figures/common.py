"""Shared style + data helpers for the ISPASS figures (defense/analysis/figures/figN_*.py).

Every figure script reads ONLY committed data dirs under defense/data/, prints the dirs it used,
and writes paper/figs/figN_<name>.pdf (+ .png preview). Sizes: single column 3.5 in, double
column 7.16 in; 8 pt fonts. Error bars = 95 % CIs over ROUNDS (round_stats.analyse).

Palettes (all validated with the dataviz skill's validate_palette.py, light mode; the slots with
contrast < 3:1 always carry a secondary encoding: marker shape, direct label or line style):
  OKABE   Okabe–Ito                 → Fig 1 regime, Fig 2 calibration
  VIBRANT Paul Tol "vibrant"        → Fig 3 latency, Fig 6 averaging
  CLASS   reference 8-slot palette  → Fig 4, Fig 7, Fig 8 (one fixed color per defense CLASS)
  Fig 5 uses a single-hue sequential ramp (noise magnitude is ordered).
"""
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))  # .../hertzbleed
DATA = os.path.join(ROOT, 'defense', 'data')
FIGS = os.path.join(ROOT, 'paper', 'figs')
sys.path.insert(0, os.path.join(ROOT, 'defense', 'analysis'))

import round_stats  # noqa: E402
import turbostat_parse  # noqa: E402

SINGLE = 3.5
DOUBLE = 7.16

OKABE = ['#0072B2', '#D55E00', '#009E73', '#E69F00', '#CC79A7', '#56B4E9']
VIBRANT = ['#0077BB', '#EE7733', '#009988', '#EE3377', '#33BBEE', '#CC3311']
CLASS = {  # one color per defense class (taxonomy), shared by Fig 4 / 7 / 8
    'baseline': '#191919',
    'Class 1 (power)': '#257de0',
    'Class 2 (frequency)': '#f47230',
    'Class 3 (scheduling)': '#00b894',
    'Class 4 (observation)': '#6a4ce2',
}
INK = '#191919'
INK2 = '#666666'
GRID = '#e6e6e6'


def style():
    plt.rcParams.update({
        'font.size': 8, 'axes.titlesize': 8, 'axes.labelsize': 8, 'xtick.labelsize': 7,
        'ytick.labelsize': 7, 'legend.fontsize': 7, 'font.family': 'sans-serif',
        'font.sans-serif': ['DejaVu Sans', 'Arial', 'Helvetica'],
        'axes.edgecolor': INK2, 'axes.labelcolor': INK, 'xtick.color': INK2, 'ytick.color': INK2,
        'text.color': INK, 'axes.linewidth': 0.6, 'xtick.major.width': 0.6,
        'ytick.major.width': 0.6, 'xtick.major.size': 2.5, 'ytick.major.size': 2.5,
        'axes.grid': True, 'grid.color': GRID, 'grid.linewidth': 0.5, 'grid.linestyle': '-',
        'axes.axisbelow': True, 'axes.spines.top': False, 'axes.spines.right': False,
        'legend.frameon': False, 'lines.linewidth': 1.4, 'lines.markersize': 4,
        'pdf.fonttype': 42, 'ps.fonttype': 42, 'savefig.dpi': 300,
        'figure.constrained_layout.use': True,
    })


def save(fig, name):
    os.makedirs(FIGS, exist_ok=True)
    for ext in ('pdf', 'png'):
        fig.savefig(os.path.join(FIGS, f'{name}.{ext}'))
    print('wrote', os.path.join(FIGS, name + '.pdf'))


def used(*dirs):
    for d in dirs:
        print('data:', os.path.relpath(d, ROOT))


def latest(pattern):
    """newest committed data dir matching a glob (by name, which ends in MMDD-HHMM)."""
    import glob
    c = sorted(glob.glob(os.path.join(DATA, pattern)))
    if not c:
        raise SystemExit(f'no data dir matches {pattern}')
    return c[-1]


def stats(d, cfg, iters=100, seed=1):
    return round_stats.analyse(d, cfg, iters, np.random.default_rng(seed))


def k99(d):
    return np.inf if d <= 0 else (4.65 / d) ** 2


def slowdown(r, ref):
    return ((r['mean0'] + r['mean1']) / (ref['mean0'] + ref['mean1']) - 1) * 100


def power(d, cfg):
    p = os.path.join(d, f'{cfg}_power.txt')
    return turbostat_parse.summary(p) if os.path.exists(p) else {}


def fmt_k99(r):
    """K99 for text: point value if the leak is significant (Δ's 95 % CI over rounds excludes 0),
    else only the bound from the d CI's upper end, '≥ (4.65/d_hi)²'."""
    if leaks(r):
        return f"{k99(r['d']):.0f}"
    return f"≥{k99(r['d_hi']):.0f}"


def leaks(r):
    return r['delta_lo'] > 0 or r['delta_hi'] < 0
