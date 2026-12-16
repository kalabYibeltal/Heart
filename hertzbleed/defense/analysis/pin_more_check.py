#!/usr/bin/env python3
"""Stop criterion for the pin-more run: K99 lower bound (4.65/d_hi)^2 > TARGET for every config."""
import sys, numpy as np
sys.path.insert(0, __file__.rsplit('/', 1)[0])
import round_stats
d, target = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 300
ok = True
for cfg in ('none', 'pin_18', 'pin_min'):
    r = round_stats.analyse(d, cfg, 100, np.random.default_rng(1))
    if r is None:
        print(cfg, 'n/a'); ok = False; continue
    k = (4.65 / r['d_hi']) ** 2 if r['d_hi'] > 0 else float('inf')
    print(f"{cfg:8s} rounds={r.get('n', '?')} d={r['d']:.3f} [{r['d_lo']:.3f},{r['d_hi']:.3f}] K99>={k:.0f} "
          f"delta={r['delta']:+.2f} [{r['delta_lo']:+.2f},{r['delta_hi']:+.2f}]")
    if cfg != 'none' and k <= target:
        ok = False
print('TARGET_MET' if ok else 'not yet')
