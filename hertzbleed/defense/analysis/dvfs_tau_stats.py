#!/usr/bin/env python3
"""DVFS reaction time τ from dvfs_tau output (freq.csv[.gz]).

For each recorder and direction (up = LO→HI data, power rises → frequency falls; down = reverse):
  old = mean MHz over [-10, 0) ms before the switch, new = mean over the last half of the phase.
  Mean step response m(t) over all transitions; τ63 / τ90 = first bin-end time where
  (m(t)-old)/(new-old) reaches 0.63 / 0.90 and stays there for the following 2 ms.
  Per-transition τ90 on 1 ms-smoothed traces → median [IQR].
  dvfs_tau_stats.py DIR [DIR ...]
"""
import os
import sys

import numpy as np
import pandas as pd


def load(d):
    p = os.path.join(d, 'freq.csv.gz')
    return pd.read_csv(p if os.path.exists(p) else os.path.join(d, 'freq.csv'))


def first_cross(t_end, frac, level, hold_us=2000):
    ok = frac >= level
    for i in range(len(ok)):
        if ok[i]:
            j = np.searchsorted(t_end, t_end[i] + hold_us)
            if ok[i:j].all():
                return t_end[i]
    return np.nan


def per_trans(g, level=0.9):
    taus = []
    for _, h in g.groupby('trans'):
        h = h.sort_values('t_us')
        pre = h[(h.t_us < 0)].mhz.mean()
        tail = h[h.t_us >= h.t_us.max() / 2].mhz.mean()
        if not np.isfinite(pre) or abs(tail - pre) < 30:
            continue
        fine = h[(h.t_us >= 0) & (h.width_us < 1000)]
        sm = fine.mhz.rolling(10, min_periods=5).mean().to_numpy()  # 1 ms
        coarse = h[h.width_us >= 1000]
        t = np.r_[fine.t_us + fine.width_us, coarse.t_us + coarse.width_us].astype(float)
        m = np.r_[sm, coarse.mhz.to_numpy()]
        taus.append(first_cross(t, (m - pre) / (tail - pre), level))
    return np.array(taus)


def analyse(d):
    f = load(d)
    f = f[f.mhz > 0]
    out = []
    for (cpu, dr), g in f.groupby(['rec_cpu', 'dir']):
        m = g.groupby(['t_us', 'width_us']).mhz.mean().reset_index().sort_values('t_us')
        old = m[m.t_us < 0].mhz.mean()
        new = m[m.t_us >= m.t_us.max() / 2].mhz.mean()
        post = m[m.t_us >= 0]
        t_end = (post.t_us + post.width_us).to_numpy(float)
        frac = ((post.mhz - old) / (new - old)).to_numpy()
        pt = per_trans(g)
        out.append(dict(dir=dr, cpu=cpu, old=old, new=new, step=new - old,
                        tau10=first_cross(t_end, frac, 0.10), tau63=first_cross(t_end, frac, 0.63),
                        tau90=first_cross(t_end, frac, 0.90), n=g.trans.nunique(),
                        pt_med=np.nanmedian(pt) if len(pt) else np.nan,
                        pt_q1=np.nanpercentile(pt, 25) if len(pt) else np.nan,
                        pt_q3=np.nanpercentile(pt, 75) if len(pt) else np.nan))
    return pd.DataFrame(out)


def main(dirs):
    for d in dirs:
        r = analyse(d)
        print(f'== {d}')
        for _, x in r.iterrows():
            print(f"  cpu{x.cpu:<3} {x.dir:4} {x.old:6.0f} → {x.new:6.0f} MHz (Δ {x.step:+5.0f})  "
                  f"τ10 {x.tau10 / 1e3:7.1f} ms  τ63 {x.tau63 / 1e3:7.1f} ms  τ90 {x.tau90 / 1e3:7.1f} ms  "
                  f"per-trans τ90 median {x.pt_med / 1e3:.1f} [{x.pt_q1 / 1e3:.1f}, {x.pt_q3 / 1e3:.1f}] ms  (n={x.n})")


if __name__ == '__main__':
    main(sys.argv[1:])
