#!/usr/bin/env python3
"""Masked SIKEp751 ladder / DeriveSecretB cost ESTIMATE from the masking microbenchmark.

Input dir (run_class1.sh `mask` step): bench.txt (go test -bench 'Masking|DecapsParts|LadderDefenses',
-count 10), opcount.txt (OPCOUNT lines from -tags hbcount). Medians over the 10 repetitions.

Model (2-share additive masking, one fresh mask per product; masking_bench_test.go):
  T_arith  = M·t_mul + S·t_sqr + I·t_inv            (unmasked F_p² mul/sqr/inv time inside the part)
  T_other  = T_plain − T_arith                      (adds, subs, cswaps, control: all linear)
  T_masked = M·t_mmul + S·t_msqr + I·t_inv·(t_mmul/t_mul) + 2·T_other
Linear ops act share-wise (2×). NOT modelled (so this is a LOWER bound): masking the scalar bit in
cswap (needs Boolean→arithmetic conversion), masked inversion beyond the mul ratio, and any
higher-order (≥2-share) protection.

Writes <dir>/estimate.json and prints a table.
"""
import json
import os
import re
import statistics
import sys


def bench(path):
    ns = {}
    for line in open(path):
        m = re.match(r'Benchmark(\S+?)(?:-\d+)?\s+\d+\s+([\d.]+) ns/op', line)
        if m:
            ns.setdefault(m.group(1), []).append(float(m.group(2)))
    return {k: statistics.median(v) for k, v in ns.items()}


def opcounts(path):
    out = {}
    for line in open(path):
        m = re.match(r'OPCOUNT (\S+) mul=(\d+) sqr=(\d+) inv=(\d+)', line)
        if m:
            out[m.group(1)] = dict(mul=int(m.group(2)), sqr=int(m.group(3)), inv=int(m.group(4)))
    return out


def main(d):
    b = bench(os.path.join(d, 'bench.txt'))
    oc = opcounts(os.path.join(d, 'opcount.txt'))
    t = {k: b[f'Masking/{k}'] for k in ('mul', 'sqr', 'inv', 'add', 'rand_fp2', 'masked_mul', 'masked_sqr', 'masked_add')}
    res = dict(op_ns=t, op_ratio=dict(mul=t['masked_mul'] / t['mul'], sqr=t['masked_sqr'] / t['sqr'],
                                      add=t['masked_add'] / t['add']), parts={})
    print(f"{'op':12} {'plain ns':>9} {'masked ns':>10} {'ratio':>6}")
    for k in ('mul', 'sqr', 'add'):
        print(f"{k:12} {t[k]:9.1f} {t['masked_' + k]:10.1f} {t['masked_' + k] / t[k]:6.2f}")
    print(f"{'inv':12} {t['inv']:9.1f}   (masked: scaled by the mul ratio)")
    print(f"{'rand_fp2':12} {t['rand_fp2']:9.1f}   (one per masked product)")
    print()
    for part, key in (('ladder', 'DecapsParts/ladder'), ('derive_b', 'DecapsParts/derive_b')):
        c, T = oc[part], b[key]
        arith = c['mul'] * t['mul'] + c['sqr'] * t['sqr'] + c['inv'] * t['inv']
        other = max(T - arith, 0.0)
        masked = (c['mul'] * t['masked_mul'] + c['sqr'] * t['masked_sqr']
                  + c['inv'] * t['inv'] * t['masked_mul'] / t['mul'] + 2 * other)
        res['parts'][part] = dict(counts=c, plain_ns=T, arith_ns=arith, other_ns=other, masked_ns=masked,
                                  ratio=masked / T)
        print(f"{part:9} M={c['mul']:6d} S={c['sqr']:6d} I={c['inv']}  plain {T / 1e6:7.2f} ms "
              f"(F_p² mul/sqr/inv {arith / T * 100:4.1f}%)  masked ≈ {masked / 1e6:7.2f} ms  ×{masked / T:.2f} (lower bound)")
    lad = {k[len('LadderDefenses/'):]: v for k, v in b.items() if k.startswith('LadderDefenses/')}
    res['ladder_bench_ns'] = lad
    if lad:
        print('\nladder variants (Go bench, ns/op): ' + ', '.join(f'{k} {v / 1e6:.2f} ms' for k, v in lad.items()))
    json.dump(res, open(os.path.join(d, 'estimate.json'), 'w'), indent=1)


if __name__ == '__main__':
    main(sys.argv[1])
