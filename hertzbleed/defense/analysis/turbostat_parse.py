#!/usr/bin/env python3
"""Parse `turbostat -q -s Package,Busy%,Bzy_MHz,PkgWatt -i N` output into per-package samples.

turbostat on kernel 5.4 prints one row PER CPU (Package, Busy%, Bzy_MHz), with PkgWatt only on
the first CPU of each package, plus a '-' summary row. A sample = one block (header ... rows).
Per package and block:  busy = mean Busy% over its CPUs,  mhz = Busy%-weighted mean Bzy_MHz,
watt = PkgWatt.  `busy_min` keeps only attack-phase blocks (the ~10 s single-threaded setup of
sike_local has package busy ≈ 3–6%).  Lines starting with '#' (round markers) are skipped.

  turbostat_parse.py FILE [FILE ...] [--busy-min 50]   → per-package mean MHz / W per file
"""
import argparse
import sys
from collections import defaultdict

import numpy as np


def blocks(path):
    cur = None
    for line in open(path, errors='replace'):
        p = line.split()
        if not p or line.startswith('#'):
            continue
        if p[0] == 'Package':
            if cur:
                yield cur
            cur = defaultdict(lambda: {'busy': [], 'mhz': [], 'w': None})
            continue
        if cur is None or p[0] == '-':
            continue
        try:
            pk, busy, mhz = int(p[0]), float(p[1]), float(p[2])
        except (ValueError, IndexError):
            continue
        d = cur[pk]
        d['busy'].append(busy)
        d['mhz'].append(mhz)
        if len(p) >= 4:
            d['w'] = float(p[3])
    if cur:
        yield cur


def samples(path, busy_min=50.0):
    """list of dicts {pkg: (busy, mhz, watt)} for blocks where EVERY package is busy."""
    out = []
    for b in blocks(path):
        s = {}
        for pk, d in b.items():
            busy = np.array(d['busy'])
            mhz = np.array(d['mhz'])
            if busy.sum() <= 0 or d['w'] is None:
                continue
            s[pk] = (busy.mean(), float((busy * mhz).sum() / busy.sum()), d['w'])
        if s and all(v[0] >= busy_min for v in s.values()):
            out.append(s)
    return out


def summary(path, busy_min=50.0):
    """{pkg: dict(mhz, w, busy, n, mhz_sd, w_sd)} averaged over attack-phase blocks."""
    ss = samples(path, busy_min)
    res = {}
    for pk in sorted({k for s in ss for k in s}):
        v = np.array([s[pk] for s in ss if pk in s])
        res[pk] = dict(busy=v[:, 0].mean(), mhz=v[:, 1].mean(), w=v[:, 2].mean(), n=len(v),
                       mhz_sd=v[:, 1].std(ddof=1) if len(v) > 1 else 0.0,
                       w_sd=v[:, 2].std(ddof=1) if len(v) > 1 else 0.0)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('files', nargs='+')
    ap.add_argument('--busy-min', type=float, default=50.0)
    a = ap.parse_args()
    for f in a.files:
        s = summary(f, a.busy_min)
        print(f, ' '.join(f"pkg{p}: {v['mhz']:.0f} MHz {v['w']:.1f} W busy {v['busy']:.0f}% (n={v['n']})"
                          for p, v in s.items()))


if __name__ == '__main__':
    sys.exit(main())
