// dvfs_tau.c — DVFS reaction time τ to a DATA-dependent power step (the Hertzbleed physics).
//
// Every online CPU runs the SAME instruction stream (4 independent AVX2 vpmuludq per
// iteration, throughput-bound, so cycles per iteration do not depend on data). Only the
// OPERANDS change: phase LO = all-zero operands (low switching power), phase HI = random
// operands (high HW/HD). A controller flips the phase every --phase-ms on all CPUs at once.
// Under a power cap the package must re-balance its frequency after each flip; τ is how long
// that takes. This replaces the unmeasured "~1 ms" in physics finding 2.
//
// Recorder threads (--rec, one per package by default) read their OWN IA32_APERF/IA32_MPERF
// (local /dev/cpu/N/msr pread, no IPI) every --bin-us (100 µs) → busy MHz = TSC_MHz·ΔA/ΔM.
// The controller thread samples MSR_PKG_ENERGY_STATUS of each package every 1 ms.
//
// Output (stdout = summary; files in --out DIR):
//   freq.csv   rec_cpu,trans,dir,t_us,width_us,mhz   bins relative to each phase switch:
//              100 µs bins over [-10 ms, +100 ms), then 10 ms bins to the next switch
//   power.csv  trans,dir,t_ms,pkg0_w,pkg1_w         1 ms over [-10, +200) ms, then every 10 ms
//   dir: up = LO→HI data (power rises), down = HI→LO.
//
// Usage: sudo ./dvfs_tau --out DIR [--phase-ms 3000] [--trans 50] [--bin-us 100] [--rec 2,10]
//   --trans N = N transitions in EACH direction (2N phases after a warm-up phase).
// Needs root + `modprobe msr`. Run with the RAPL cap of interest set (hbctl.sh rapl-set-pkg).
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <errno.h>
#include <fcntl.h>
#include <immintrin.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include <x86intrin.h>

#define MAXCPU 256
#define MAXREC 8
#define MAXSW 1024
#define INNER 256  // vpmuludq iterations between clock checks (~0.5 µs)

static double tsc_mhz;
static int ncpu, cpus[MAXCPU];
static int nrec, rec_cpu[MAXREC];
static int phase_ms = 3000, ntrans = 50, bin_us = 100;
static const char *outdir;

static atomic_int phase;   // 0 = LO data, 1 = HI data
static atomic_int stop, ready;
static uint64_t sw_tsc[MAXSW];  // tsc at each phase switch; sw 0 = start of warm-up phase
static int sw_phase[MAXSW], nsw;

typedef struct { uint64_t tsc, aperf, mperf; } samp_t;
static samp_t *rec_s[MAXREC];
static size_t rec_n[MAXREC], rec_cap;

static uint64_t *pw_tsc;  // controller power samples (energy in raw units per package)
static uint32_t *pw_e[2];
static size_t pw_n, pw_cap;
static double e_unit;
static int pkg_cpu[2] = {-1, -1}, npkg;

static double now_s(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC_RAW, &t);
	return t.tv_sec + t.tv_nsec * 1e-9;
}

static double measure_tsc_mhz(void)
{
	double a = now_s();
	uint64_t t0 = __rdtsc();
	while (now_s() - a < 0.2)
		;
	return (__rdtsc() - t0) / ((now_s() - a) * 1e6);
}

static int msr_open(int cpu)
{
	char p[64];
	snprintf(p, sizeof p, "/dev/cpu/%d/msr", cpu);
	int fd = open(p, O_RDONLY);
	if (fd < 0) {
		perror(p);
		exit(1);
	}
	return fd;
}

static uint64_t rdmsr_fd(int fd, uint32_t reg)
{
	uint64_t v;
	if (pread(fd, &v, 8, reg) != 8) {
		perror("pread msr");
		exit(1);
	}
	return v;
}

static void pin(int cpu)
{
	cpu_set_t s;
	CPU_ZERO(&s);
	CPU_SET(cpu, &s);
	if (pthread_setaffinity_np(pthread_self(), sizeof s, &s)) {
		fprintf(stderr, "affinity cpu %d failed\n", cpu);
		exit(1);
	}
}

// 64 bytes of operand data per phase: 4 × (a, b) ymm pairs
static __m256i data_lo[8], data_hi[8];

static void *worker(void *arg)
{
	int cpu = (int)(intptr_t)arg, ri = -1, fd = -1;
	pin(cpu);
	for (int i = 0; i < nrec; i++)
		if (rec_cpu[i] == cpu)
			ri = i;
	if (ri >= 0)
		fd = msr_open(cpu);
	uint64_t bin_ticks = (uint64_t)(bin_us * tsc_mhz), next = 0;
	int ph = -1;
	__m256i a0 = _mm256_setzero_si256(), a1 = a0, a2 = a0, a3 = a0, b0 = a0, b1 = a0, b2 = a0, b3 = a0, r0, r1, r2, r3;
	atomic_fetch_add(&ready, 1);
	while (!atomic_load_explicit(&stop, memory_order_relaxed)) {
		int p = atomic_load_explicit(&phase, memory_order_relaxed);
		if (p != ph) {
			const __m256i *d = p ? data_hi : data_lo;
			a0 = d[0]; a1 = d[1]; a2 = d[2]; a3 = d[3];
			b0 = d[4]; b1 = d[5]; b2 = d[6]; b3 = d[7];
			ph = p;
		}
		for (int k = 0; k < INNER; k++) {
			// barriers: operands "change" every iteration so the multiplies are not hoisted
			asm volatile("" : "+x"(a0), "+x"(a1), "+x"(a2), "+x"(a3));
			asm volatile("" : "+x"(b0), "+x"(b1), "+x"(b2), "+x"(b3));
			r0 = _mm256_mul_epu32(a0, b0);
			r1 = _mm256_mul_epu32(a1, b1);
			r2 = _mm256_mul_epu32(a2, b2);
			r3 = _mm256_mul_epu32(a3, b3);
			asm volatile("" ::"x"(r0), "x"(r1), "x"(r2), "x"(r3));
		}
		if (ri >= 0) {
			uint64_t t = __rdtsc();
			if (t >= next && rec_n[ri] < rec_cap) {
				samp_t *s = &rec_s[ri][rec_n[ri]++];
				s->aperf = rdmsr_fd(fd, 0xE8);
				s->mperf = rdmsr_fd(fd, 0xE7);
				s->tsc = t;
				next = (next ? next : t) + bin_ticks;
				if (next < t)
					next = t + bin_ticks;
			}
		}
	}
	return NULL;
}

// average busy MHz of recorder ri over tsc window [t0, t1) (sample-to-sample deltas whose
// END tsc lies in the window); NaN if empty
static double mhz_in(int ri, uint64_t t0, uint64_t t1, size_t *hint)
{
	samp_t *s = rec_s[ri];
	size_t i = *hint;
	while (i > 1 && s[i - 1].tsc >= t0)
		i--;
	while (i < rec_n[ri] && s[i].tsc < t0)
		i++;
	if (i == 0)
		i = 1;
	uint64_t da = 0, dm = 0;
	size_t j = i;
	for (; j < rec_n[ri] && s[j].tsc < t1; j++) {
		da += s[j].aperf - s[j - 1].aperf;
		dm += s[j].mperf - s[j - 1].mperf;
	}
	*hint = i;
	return dm ? tsc_mhz * (double)da / dm : -1;
}

static double pw_in(int pk, uint64_t t0, uint64_t t1, size_t *hint)
{
	size_t i = *hint;
	while (i > 0 && pw_tsc[i] > t0)
		i--;
	while (i + 1 < pw_n && pw_tsc[i + 1] <= t0)
		i++;
	size_t j = i;
	while (j + 1 < pw_n && pw_tsc[j] < t1)
		j++;
	*hint = i;
	if (j <= i)
		return -1;
	uint32_t de = pw_e[pk][j] - pw_e[pk][i];  // 32-bit wrap-safe
	return de * e_unit / ((pw_tsc[j] - pw_tsc[i]) / (tsc_mhz * 1e6));
}

static void parse_list(const char *s, int *out, int *n)
{
	*n = 0;
	char *dup = strdup(s), *tok, *sp;
	for (tok = strtok_r(dup, ",", &sp); tok; tok = strtok_r(NULL, ",", &sp))
		out[(*n)++] = atoi(tok);
	free(dup);
}

int main(int argc, char **argv)
{
	const char *rec = NULL;
	for (int i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "--out") && i + 1 < argc) outdir = argv[++i];
		else if (!strcmp(argv[i], "--phase-ms") && i + 1 < argc) phase_ms = atoi(argv[++i]);
		else if (!strcmp(argv[i], "--trans") && i + 1 < argc) ntrans = atoi(argv[++i]);
		else if (!strcmp(argv[i], "--bin-us") && i + 1 < argc) bin_us = atoi(argv[++i]);
		else if (!strcmp(argv[i], "--rec") && i + 1 < argc) rec = argv[++i];
		else { fprintf(stderr, "usage: %s --out DIR [--phase-ms 3000] [--trans 50] [--bin-us 100] [--rec 2,10]\n", argv[0]); return 1; }
	}
	if (!outdir || 2 * ntrans + 2 > MAXSW) { fprintf(stderr, "need --out DIR, trans <= %d\n", MAXSW / 2 - 1); return 1; }
	mkdir(outdir, 0755);

	// online CPUs and one CPU per package
	cpu_set_t s;
	sched_getaffinity(0, sizeof s, &s);
	for (int c = 0; c < MAXCPU; c++) {
		if (!CPU_ISSET(c, &s)) continue;
		cpus[ncpu++] = c;
		char p[96];
		snprintf(p, sizeof p, "/sys/devices/system/cpu/cpu%d/topology/physical_package_id", c);
		FILE *f = fopen(p, "r");
		int pk = 0;
		if (f) { if (fscanf(f, "%d", &pk) != 1) pk = 0; fclose(f); }
		if (pk < 2 && pkg_cpu[pk] < 0) { pkg_cpu[pk] = c; npkg = pk + 1 > npkg ? pk + 1 : npkg; }
	}
	if (rec) parse_list(rec, rec_cpu, &nrec);
	else { for (int p = 0; p < npkg; p++) rec_cpu[nrec++] = pkg_cpu[p] + 2; }  // avoid cpu0 (controller)

	tsc_mhz = measure_tsc_mhz();
	int fd0 = msr_open(pkg_cpu[0]), fdp[2] = {fd0, npkg > 1 ? msr_open(pkg_cpu[1]) : -1};
	e_unit = 1.0 / (1 << ((rdmsr_fd(fd0, 0x606) >> 8) & 0x1f));

	// operand data: LO = zeros, HI = random 64-bit lanes
	srand(12345);
	for (int i = 0; i < 8; i++) {
		data_lo[i] = _mm256_setzero_si256();
		uint64_t v[4];
		for (int j = 0; j < 4; j++) v[j] = ((uint64_t)rand() << 33) ^ ((uint64_t)rand() << 11) ^ rand();
		data_hi[i] = _mm256_loadu_si256((const __m256i *)v);
	}

	double total_s = (2.0 * ntrans + 1) * phase_ms / 1000.0;
	rec_cap = (size_t)(total_s * 1e6 / bin_us * 1.2) + 1000;
	for (int i = 0; i < nrec; i++) rec_s[i] = calloc(rec_cap, sizeof(samp_t));
	pw_cap = (size_t)(total_s * 1000 * 1.2) + 1000;
	pw_tsc = calloc(pw_cap, 8);
	pw_e[0] = calloc(pw_cap, 4);
	pw_e[1] = calloc(pw_cap, 4);

	atomic_store(&phase, 0);  // warm-up phase = LO
	pthread_t th[MAXCPU];
	for (int i = 0; i < ncpu; i++) pthread_create(&th[i], NULL, worker, (void *)(intptr_t)cpus[i]);
	while (atomic_load(&ready) < ncpu) ;
	pin(cpus[0]);

	// controller: phase schedule + 1 ms power sampling
	struct timespec next;
	clock_gettime(CLOCK_MONOTONIC, &next);
	int ticks_per_phase = phase_ms, tick = 0;
	sw_tsc[0] = __rdtsc(); sw_phase[0] = 0; nsw = 1;
	for (;;) {
		next.tv_nsec += 1000000;
		if (next.tv_nsec >= 1000000000) { next.tv_nsec -= 1000000000; next.tv_sec++; }
		while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, NULL) == EINTR) ;
		if (pw_n < pw_cap) {
			pw_tsc[pw_n] = __rdtsc();
			for (int p = 0; p < npkg; p++) pw_e[p][pw_n] = (uint32_t)rdmsr_fd(fdp[p], 0x611);
			pw_n++;
		}
		if (++tick % ticks_per_phase == 0) {
			if (nsw == 2 * ntrans + 1) break;
			int np = 1 - atomic_load(&phase);
			sw_tsc[nsw] = __rdtsc();
			atomic_store(&phase, np);
			sw_phase[nsw++] = np;
		}
	}
	uint64_t end_tsc = __rdtsc();
	atomic_store(&stop, 1);
	for (int i = 0; i < ncpu; i++) pthread_join(th[i], NULL);

	// ---- output ----
	char path[512];
	snprintf(path, sizeof path, "%s/freq.csv", outdir);
	FILE *ff = fopen(path, "w");
	fprintf(ff, "rec_cpu,trans,dir,t_us,width_us,mhz\n");
	uint64_t tk_us = (uint64_t)tsc_mhz;
	for (int ri = 0; ri < nrec; ri++) {
		size_t hint = 1;
		for (int k = 1; k < nsw; k++) {
			uint64_t S = sw_tsc[k], E = k + 1 < nsw ? sw_tsc[k + 1] : end_tsc;
			const char *dir = sw_phase[k] ? "up" : "down";
			for (long t = -10000; t < 100000; t += bin_us) {
				uint64_t a = S + t * (long)tk_us, b = a + bin_us * tk_us;
				if (b > E) break;
				fprintf(ff, "%d,%d,%s,%ld,%d,%.1f\n", rec_cpu[ri], k, dir, t, bin_us, mhz_in(ri, a, b, &hint));
			}
			for (uint64_t a = S + 100000 * tk_us; a + 10000 * tk_us <= E; a += 10000 * tk_us)
				fprintf(ff, "%d,%d,%s,%lu,%d,%.1f\n", rec_cpu[ri], k, dir, (a - S) / tk_us, 10000,
					mhz_in(ri, a, a + 10000 * tk_us, &hint));
		}
	}
	fclose(ff);
	snprintf(path, sizeof path, "%s/power.csv", outdir);
	FILE *fp = fopen(path, "w");
	fprintf(fp, "trans,dir,t_ms,pkg0_w,pkg1_w\n");
	size_t h0 = 0, h1 = 0;
	for (int k = 1; k < nsw; k++) {
		uint64_t S = sw_tsc[k], E = k + 1 < nsw ? sw_tsc[k + 1] : end_tsc;
		const char *dir = sw_phase[k] ? "up" : "down";
		for (long t = -10; ; t += t < 200 ? 1 : 10) {
			int w = t < 200 ? 1 : 10;
			uint64_t a = S + t * 1000 * (long)tk_us, b = a + w * 1000 * tk_us;
			if (b > E) break;
			fprintf(fp, "%d,%s,%ld,%.2f,%.2f\n", k, dir, t, pw_in(0, a, b, &h0), npkg > 1 ? pw_in(1, a, b, &h1) : -1.0);
		}
	}
	fclose(fp);

	// summary: steady state = last half of each phase
	printf("tsc_mhz=%.1f cpus=%d recorders=", tsc_mhz, ncpu);
	for (int i = 0; i < nrec; i++) printf("%d%s", rec_cpu[i], i + 1 < nrec ? "," : "");
	printf(" phase_ms=%d trans=%d bin_us=%d samples=", phase_ms, ntrans, bin_us);
	for (int i = 0; i < nrec; i++) printf("%zu%s", rec_n[i], i + 1 < nrec ? "," : "\n");
	for (int ri = 0; ri < nrec; ri++) {
		double sum[2] = {0}, n[2] = {0};
		size_t hint = 1;
		for (int k = 1; k < nsw; k++) {
			uint64_t S = sw_tsc[k], E = k + 1 < nsw ? sw_tsc[k + 1] : end_tsc;
			double m = mhz_in(ri, S + (E - S) / 2, E, &hint);
			if (m > 0) { sum[sw_phase[k]] += m; n[sw_phase[k]]++; }
		}
		printf("cpu%d steady busy MHz: LO data %.0f  HI data %.0f  (Δ %+.0f MHz)\n", rec_cpu[ri],
		       sum[0] / n[0], sum[1] / n[1], sum[1] / n[1] - sum[0] / n[0]);
	}
	for (int p = 0; p < npkg; p++) {
		double sum[2] = {0}, n[2] = {0};
		size_t hint = 0;
		for (int k = 1; k < nsw; k++) {
			uint64_t S = sw_tsc[k], E = k + 1 < nsw ? sw_tsc[k + 1] : end_tsc;
			double w = pw_in(p, S + (E - S) / 2, E, &hint);
			if (w > 0) { sum[sw_phase[k]] += w; n[sw_phase[k]]++; }
		}
		printf("pkg%d steady W: LO %.1f  HI %.1f\n", p, sum[0] / n[0], sum[1] / n[1]);
	}
	return 0;
}
