#!/usr/bin/env python3
"""Summarize cost_eval.sh raw.txt ("arm round ns_per_op"): mean ms per decaps per arm and the
overhead vs `none` with a 95% t-interval over ROUNDS (paired by round: ratio arm_r / none_r)."""
import sys
from collections import defaultdict
import numpy as np
from scipy import stats


def main(path, ref='none'):
    v = defaultdict(dict)
    order = []
    for line in open(path):
        p = line.split()
        if len(p) != 3 or not p[2].replace('.', '').isdigit():
            continue
        a, r, ns = p[0], int(p[1]), float(p[2])
        if a not in order:
            order.append(a)
        v[a][r] = ns / 1e6
    base = v[ref]
    print(f"{'arm':16} {'ms/decaps':>10} {'sd':>6} {'overhead vs ' + ref + ' [95% CI over rounds]':>36}")
    for a in order:
        ms = np.array(list(v[a].values()))
        rs = sorted(set(v[a]) & set(base))
        ratio = np.array([v[a][r] / base[r] for r in rs]) * 100 - 100
        if len(ratio) > 1 and a != ref:
            h = stats.t.ppf(0.975, len(ratio) - 1) * ratio.std(ddof=1) / np.sqrt(len(ratio))
            ov = f"{ratio.mean():+7.1f}% [{ratio.mean() - h:+.1f}, {ratio.mean() + h:+.1f}]"
        else:
            ov = '—'
        print(f"{a:16} {ms.mean():10.2f} {ms.std(ddof=1) if len(ms) > 1 else 0:6.2f} {ov:>36}")


if __name__ == '__main__':
    main(*sys.argv[1:])
