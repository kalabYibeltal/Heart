// toycln.c — exhaustive toy-prime check of CIRCL's Hertzbleed fix (CLN validation, 10923e8).
//
// Question (CLAUDE.md "Class 1 — CIRCL validation", item 4a): is there ANY input
// (x(P), x(Q), x(P-Q)) that PASSES the CLN test and still makes CIRCL's 3-point ladder hit a
// SECRET-DEPENDENT zero (X=0 or Z=0 in a register, or a zero temporary inside xDbladd)?
//
// Over a toy SIDH prime p = 2^e2 * 3^e3 - 1 (p = 3 mod 4, F_p2 = F_p[i]/(i^2+1)) we use the
// exact x-only formulas of the p751 code (RecoverCoordinateA, CalcCurveParamsEquiv3, Pow3k,
// PublicKeyValidation, xDbladd, scalarMul3PtRef, all with C = 1 as in DeriveSecretB) and:
//   1. for EVERY A in F_p2 (singular A = +-2 included), find every x whose CLN order is exactly
//      3^e3 (Pow3k e3-1 times: Z != 0; once more: Z == 0);
//   2. for every ordered pair (x1, x2) of those passing check 2 (independence), solve the
//      quadratic for the x3 with RecoverCoordinateA(x1, x2, x3) == A (then recompute A with the
//      exact formula). This enumerates ALL inputs that pass CLN (x1 x2 x3 != 0 is forced by
//      the checks; check 0 also rejects x3 == 0);
//   3. for every accepted input and EVERY key m in [0, 2^nbits), nbits = floor(log2 3^e3),
//      run the ladder and record, per step, which registers/temporaries are zero;
//   4. positive control: random inputs (most REJECTED by CLN) through the same ladder probe.
// A zero is "key-dependent" if the per-step zero pattern is not identical for all keys.
//
//   gcc -O2 -fopenmp -o toycln toycln.c && ./toycln 4 3          # p = 431
//   ./toycln E2 E3 [control_samples]
#include <math.h>
#include <omp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static uint32_t P;             // the prime
static uint32_t E3, NBITS;     // CLN exponent, B key bits
typedef struct { uint32_t a, b; } fp2;  // a + b i

static inline uint32_t fadd(uint32_t x, uint32_t y) { uint32_t s = x + y; return s >= P ? s - P : s; }
static inline uint32_t fsub(uint32_t x, uint32_t y) { return x >= y ? x - y : x + P - y; }
static inline uint32_t fmul(uint32_t x, uint32_t y) { return (uint32_t)((uint64_t)x * y % P); }
static inline fp2 add(fp2 x, fp2 y) { return (fp2){fadd(x.a, y.a), fadd(x.b, y.b)}; }
static inline fp2 sub(fp2 x, fp2 y) { return (fp2){fsub(x.a, y.a), fsub(x.b, y.b)}; }
static inline fp2 mul(fp2 x, fp2 y) {
  return (fp2){fsub(fmul(x.a, y.a), fmul(x.b, y.b)), fadd(fmul(x.a, y.b), fmul(x.b, y.a))};
}
static inline fp2 sqr(fp2 x) { return mul(x, x); }
static inline int isz(fp2 x) { return x.a == 0 && x.b == 0; }
static inline int eq(fp2 x, fp2 y) { return x.a == y.a && x.b == y.b; }
static inline uint32_t idx(fp2 x) { return x.a + x.b * P; }
static inline fp2 elt(uint32_t k) { return (fp2){k % P, k / P}; }
static uint32_t fpow(uint32_t x, uint64_t e) {
  uint64_t r = 1, b = x;
  for (; e; e >>= 1, b = b * b % P) if (e & 1) r = r * b % P;
  return (uint32_t)r;
}
static fp2 inv(fp2 x) {  // 1/(a+bi) = (a-bi)/(a^2+b^2)
  uint32_t n = fadd(fmul(x.a, x.a), fmul(x.b, x.b)), ni = fpow(n, P - 2);
  return (fp2){fmul(x.a, ni), fmul(fsub(0, x.b), ni)};
}
static const fp2 ONE = {1, 0};

typedef struct { fp2 X, Z; } pt;

// CIRCL Pow3k with (A24+ : A24-) = (A+2C : A-2C), C = 1.
static inline pt pow3k(pt p, fp2 a24p, fp2 a24m, uint32_t k) {
  fp2 x = p.X, z = p.Z, t0, t1, t2, t3, t4, t5, t6;
  for (uint32_t i = 0; i < k; i++) {
    t0 = sub(x, z); t2 = sqr(t0); t1 = add(x, z); t3 = sqr(t1); t4 = add(t1, t0);
    t0 = sub(t1, t0); t1 = sqr(t4); t1 = sub(t1, t3); t1 = sub(t1, t2);
    t5 = mul(t3, a24p); t3 = mul(t3, t5); t6 = mul(t2, a24m); t2 = mul(t2, t6);
    t3 = sub(t2, t3); t2 = sub(t5, t6); t1 = mul(t2, t1); t2 = add(t3, t1); t2 = sqr(t2);
    x = mul(t2, t4); t1 = sub(t3, t1); t1 = sqr(t1); z = mul(t1, t0);
  }
  return (pt){x, z};
}

// CIRCL RecoverCoordinateA (C stays 1).
static fp2 recoverA(fp2 xp, fp2 xq, fp2 xr) {
  fp2 t1 = add(xp, xq), t0 = mul(xp, xq), A = mul(xr, t1);
  A = add(A, t0); t0 = mul(t0, xr); A = sub(A, ONE); t0 = add(t0, t0); t1 = add(t1, xr);
  t0 = add(t0, t0); A = sqr(A); t0 = inv(t0); A = mul(A, t0); A = sub(A, t1);
  return A;
}

// CIRCL xDbladd, instrumented: returns a bitmask of which of its 19 intermediate values are 0.
// (dblP, PaQ) = (2P, P+Q) given QmP.
static inline uint32_t xdbladd(pt *P_, pt *Q_, const pt *QmP, fp2 a24, pt *dbl, pt *paq) {
  uint32_t m = 0; int k = 0;
#define Z_(v) (m |= (uint32_t)isz(v) << k++, (v))
  fp2 t0, t1, t2, x2, z2, xa, za;
  t0 = Z_(add(P_->X, P_->Z)); t1 = Z_(sub(P_->X, P_->Z)); x2 = Z_(sqr(t0)); t2 = Z_(sub(Q_->X, Q_->Z));
  xa = Z_(add(Q_->X, Q_->Z)); t0 = Z_(mul(t0, t2)); z2 = Z_(mul(t1, t1)); t1 = Z_(mul(t1, xa));
  t2 = Z_(sub(x2, z2)); x2 = Z_(mul(x2, z2)); xa = Z_(mul(a24, t2)); za = Z_(sub(t0, t1));
  z2 = Z_(add(xa, z2)); xa = Z_(add(t0, t1)); z2 = Z_(mul(z2, t2)); za = Z_(sqr(za));
  xa = Z_(sqr(xa)); za = Z_(mul(QmP->X, za)); xa = Z_(mul(QmP->Z, xa));
#undef Z_
  dbl->X = x2; dbl->Z = z2; paq->X = xa; paq->Z = za;
  return m;
}

// Ladder trace for one key: per step, 6 register-zero bits (R0X R0Z R1X R1Z R2X R2Z, after the
// step) in reg[i] and the xDbladd temporary-zero mask in tmp[i]. Returns 1 if any zero at all.
static int ladder(fp2 x1, fp2 x2, fp2 x3, fp2 a24, uint32_t key, uint8_t *reg, uint32_t *tmp) {
  pt R1 = {x1, ONE}, R2 = {x3, ONE}, R0 = {x2, ONE}, d, s;
  uint32_t prev = 0; int any = 0;
  for (uint32_t i = 0; i < NBITS; i++) {
    uint32_t bit = key >> i & 1;
    if (prev ^ bit) { pt t = R1; R1 = R2; R2 = t; }
    prev = bit;
    tmp[i] = xdbladd(&R0, &R2, &R1, a24, &d, &s);
    R0 = d; R2 = s;
    reg[i] = isz(R0.X) | isz(R0.Z) << 1 | isz(R1.X) << 2 | isz(R1.Z) << 3 | isz(R2.X) << 4 | isz(R2.Z) << 5;
    any |= reg[i] || tmp[i];
  }
  if (prev) { pt t = R1; R1 = R2; R2 = t; }
  if (isz(R1.X) || isz(R1.Z)) any = 1, reg[NBITS - 1] |= 0x40;  // output R1 = O or T
  return any;
}

typedef struct { uint64_t any_zero, keydep_reg, keydep_tmp, keydep_any; } probe_t;

// Run all keys on one input; classify.
static void probe_input(fp2 x1, fp2 x2, fp2 x3, fp2 A, probe_t *pr, int *is_keydep) {
  fp2 a24 = mul(add(A, (fp2){2, 0}), inv((fp2){4, 0}));  // CalcAplus2Over4, C = 1
  uint8_t reg0[64], reg[64]; uint32_t tmp0[64], tmp[64];
  int any = 0, dr = 0, dt = 0;
  uint32_t nkeys = 1u << NBITS;
  for (uint32_t m = 0; m < nkeys; m++) {
    int a = ladder(x1, x2, x3, a24, m, m ? reg : reg0, m ? tmp : tmp0);
    any |= a;
    if (m) {
      dr |= memcmp(reg, reg0, NBITS) != 0;
      dt |= memcmp(tmp, tmp0, NBITS * sizeof(uint32_t)) != 0;
    }
  }
  pr->any_zero += any; pr->keydep_reg += dr; pr->keydep_tmp += dt; pr->keydep_any += dr | dt;
  *is_keydep = dr | dt;
}

// CLN (PublicKeyValidation) on a full input, returns 0 if accepted, else the failing check 0..3.
static int cln(fp2 x1, fp2 x2, fp2 x3, fp2 *Aout) {
  if (isz(x3)) return 0 + 10;                       // check 0 (Z of PmQ is 1)
  if (isz(x1) || isz(x2)) return 10 + 1;            // RecoverCoordinateA would divide by 0:
                                                    // CIRCL's inv(0)=0 -> A = -x1-x2-x3; treat as
                                                    // rejected (x=0 is T, order 2: check 1/3 fail)
  fp2 A = recoverA(x1, x2, x3); *Aout = A;
  fp2 ap = add(A, (fp2){2, 0}), am = sub(A, (fp2){2, 0});
  pt tP = pow3k((pt){x1, ONE}, ap, am, E3 - 1), tQ = pow3k((pt){x2, ONE}, ap, am, E3 - 1);
  if (isz(tP.Z) || isz(tQ.Z)) return 11;
  if (isz(sub(mul(tP.X, tQ.Z), mul(tP.Z, tQ.X)))) return 12;
  tP = pow3k(tP, ap, am, 1); tQ = pow3k(tQ, ap, am, 1);
  if (!isz(tP.Z) || !isz(tQ.Z)) return 13;
  return 0;
}

int main(int argc, char **argv) {
  if (argc < 3) { fprintf(stderr, "usage: %s E2 E3 [control_samples]\n", argv[0]); return 1; }
  uint32_t e2 = atoi(argv[1]), e3 = atoi(argv[2]);
  uint64_t nctl = argc > 3 ? strtoull(argv[3], 0, 10) : 2000000;
  uint64_t p = 1; for (uint32_t i = 0; i < e2; i++) p *= 2; for (uint32_t i = 0; i < e3; i++) p *= 3; p -= 1;
  for (uint64_t d = 2; d * d <= p; d++) if (p % d == 0) { fprintf(stderr, "p=%lu not prime\n", p); return 1; }
  if (p % 4 != 3) { fprintf(stderr, "p != 3 mod 4\n"); return 1; }
  P = (uint32_t)p;
  double l3 = log2(3.0);
  NBITS = (uint32_t)floor(e3 * l3);                       // B.SecretBitLen = floor(log2 3^e3)
  E3 = (uint32_t)((double)(NBITS + 1) / l3);              // upstream's float formula
  uint32_t N = P * P;
  printf("p=%u = 2^%u*3^%u-1  |F_p2|=%u  key bits=%u  CLN e3=%u (true e3=%u)  keys=%u\n",
         P, e2, e3, N, NBITS, E3, e3, 1u << NBITS);
  if (E3 != e3) printf("WARNING: upstream e3 formula disagrees with the true e3 at this size\n");

  // sqrt table over F_p2: sq[idx(y^2)] = idx(y) (any root)
  uint32_t *sq = malloc(sizeof(uint32_t) * N);
  for (uint32_t k = 0; k < N; k++) sq[k] = UINT32_MAX;
  for (uint32_t k = 0; k < N; k++) { fp2 y = elt(k); uint32_t s = idx(sqr(y)); if (sq[s] == UINT32_MAX) sq[s] = k; }

  uint64_t n_acc_A = 0, n_acc = 0, n_acc_sing = 0, n_recheck_fail = 0, n_acc_ordinary = 0;
  probe_t acc = {0}; uint64_t printed = 0;
  FILE *fa = fopen("accepted_A.txt", "w");
  fprintf(fa, "# A(a,b) |L| accepted_inputs #E(F_p2) supersingular\n");

#pragma omp parallel
  {
    uint32_t *L = malloc(sizeof(uint32_t) * N); pt *T = malloc(sizeof(pt) * N);
    probe_t loc = {0};
#pragma omp for schedule(dynamic, 64) reduction(+ : n_acc_A, n_acc, n_acc_sing, n_recheck_fail, n_acc_ordinary)
    for (uint32_t ai = 0; ai < N; ai++) {
      fp2 A = elt(ai), ap = add(A, (fp2){2, 0}), am = sub(A, (fp2){2, 0});
      uint32_t nl = 0;
      for (uint32_t xi = 1; xi < N; xi++) {  // x = 0 is T: never order 3^e3
        pt t = pow3k((pt){elt(xi), ONE}, ap, am, E3 - 1);
        if (isz(t.Z)) continue;
        pt u = pow3k(t, ap, am, 1);
        if (!isz(u.Z)) continue;
        L[nl] = xi; T[nl] = t; nl++;
      }
      if (!nl) continue;
      uint64_t acc_here = 0;
      for (uint32_t i = 0; i < nl; i++)
        for (uint32_t j = 0; j < nl; j++) {
          if (isz(sub(mul(T[i].X, T[j].Z), mul(T[i].Z, T[j].X)))) continue;  // check 2
          fp2 x1 = elt(L[i]), x2 = elt(L[j]);
          fp2 s = add(x1, x2), t = mul(x1, x2), tm1 = sub(t, ONE);
          // x3^2 (s^2-4t) + x3 (2 s (t-1) - 4 t (A+s)) + (t-1)^2 = 0
          fp2 four_t = add(add(t, t), add(t, t));
          fp2 qa = sub(sqr(s), four_t), qb = sub(add(mul(s, tm1), mul(s, tm1)), mul(four_t, add(A, s))), qc = sqr(tm1);
          if (isz(qa)) continue;  // x1 == x2: impossible after check 2, kept for safety
          fp2 disc = sub(sqr(qb), mul(add(add(qa, qa), add(qa, qa)), qc));
          uint32_t r = sq[idx(disc)];
          if (r == UINT32_MAX) continue;  // no x3 in F_p2 for this (A, x1, x2)
          fp2 rt = elt(r), i2a = inv(add(qa, qa)), roots[2];
          roots[0] = mul(sub(rt, qb), i2a);
          roots[1] = mul(sub((fp2){0, 0}, add(rt, qb)), i2a);
          int nr = eq(roots[0], roots[1]) ? 1 : 2;
          for (int k = 0; k < nr; k++) {
            fp2 x3 = roots[k], Ar;
            if (isz(x3)) continue;  // check 0
            if (cln(x1, x2, x3, &Ar) != 0 || !eq(Ar, A)) { n_recheck_fail++; continue; }
            acc_here++;
            int kd; probe_input(x1, x2, x3, A, &loc, &kd);
            if (kd) {
#pragma omp critical
              if (printed++ < 20)
                printf("ACCEPTED+KEYDEP-ZERO A=(%u,%u) x1=(%u,%u) x2=(%u,%u) x3=(%u,%u)\n", A.a, A.b,
                       x1.a, x1.b, x2.a, x2.b, x3.a, x3.b);
            }
          }
        }
      if (!acc_here) continue;
      // point count #E_A(F_p2) = 1 + sum_x (1 + chi(x^3 + A x^2 + x)); supersingular <=> #E = 1 mod p
      uint64_t ne = 1;
      for (uint32_t xi = 0; xi < N; xi++) {
        fp2 x = elt(xi), f = mul(x, add(mul(x, add(x, A)), ONE));
        ne += isz(f) ? 1 : (sq[idx(f)] != UINT32_MAX ? 2 : 0);
      }
      int ss = ne % P == 1, sing = (A.b == 0 && (A.a == 2 || A.a == P - 2));
      n_acc_A++; n_acc += acc_here; n_acc_sing += sing ? acc_here : 0; n_acc_ordinary += (!ss && !sing) ? acc_here : 0;
#pragma omp critical
      fprintf(fa, "%u %u %u %lu %lu %d%s\n", A.a, A.b, nl, acc_here, ne, ss, sing ? " SINGULAR" : "");
    }
#pragma omp critical
    { acc.any_zero += loc.any_zero; acc.keydep_reg += loc.keydep_reg; acc.keydep_tmp += loc.keydep_tmp; acc.keydep_any += loc.keydep_any; }
    free(L); free(T);
  }
  fclose(fa);
  printf("ACCEPTED: curves A=%lu  inputs=%lu (singular-A %lu, ordinary-A %lu)  recheck_fail=%lu\n",
         n_acc_A, n_acc, n_acc_sing, n_acc_ordinary, n_recheck_fail);
  printf("ACCEPTED: inputs with any zero=%lu  key-dependent zero: registers=%lu temporaries=%lu any=%lu\n",
         acc.any_zero, acc.keydep_reg, acc.keydep_tmp, acc.keydep_any);

  // Positive control: uniform random (x1, x2, x3) in (F_p2*)^3, classified by the CLN verdict.
  probe_t rej = {0}, ok = {0}; uint64_t nrej[4] = {0}, nok = 0;
#pragma omp parallel
  {
    probe_t lr = {0}, lo = {0}; uint64_t lnrej[4] = {0}, lnok = 0;
    uint64_t st = 0x9E3779B97F4A7C15ull * (omp_get_thread_num() + 1);
#pragma omp for
    for (uint64_t s = 0; s < nctl; s++) {
      fp2 x[3];
      for (int k = 0; k < 3; k++) { do { st ^= st << 13; st ^= st >> 7; st ^= st << 17; } while ((uint32_t)(st % N) == 0); x[k] = elt(st % N); }
      fp2 A; int c = cln(x[0], x[1], x[2], &A), kd;
      if (c) { lnrej[c - 10]++; probe_input(x[0], x[1], x[2], A, &lr, &kd); }
      else { lnok++; probe_input(x[0], x[1], x[2], A, &lo, &kd); }
    }
#pragma omp critical
    {
      for (int k = 0; k < 4; k++) nrej[k] += lnrej[k];
      nok += lnok;
      rej.any_zero += lr.any_zero; rej.keydep_reg += lr.keydep_reg; rej.keydep_tmp += lr.keydep_tmp; rej.keydep_any += lr.keydep_any;
      ok.any_zero += lo.any_zero; ok.keydep_reg += lo.keydep_reg; ok.keydep_tmp += lo.keydep_tmp; ok.keydep_any += lo.keydep_any;
    }
  }
  uint64_t nr = nrej[0] + nrej[1] + nrej[2] + nrej[3];
  printf("CONTROL random=%lu: rejected=%lu (chk1 %lu chk2 %lu chk3 %lu)  accepted=%lu\n", nctl, nr, nrej[1], nrej[2], nrej[3], nok);
  printf("CONTROL rejected: any zero=%lu  key-dependent: registers=%lu temporaries=%lu any=%lu (%.3f%%)\n",
         rej.any_zero, rej.keydep_reg, rej.keydep_tmp, rej.keydep_any, nr ? 100.0 * rej.keydep_any / nr : 0);
  printf("CONTROL accepted: any zero=%lu  key-dependent any=%lu\n", ok.any_zero, ok.keydep_any);
  free(sq);
  return 0;
}
