// gl_sched.c — simplified user-space "Goldilocks-style" online P-state scheduler (c220g1 msr, c220g5 hwp).
//
// NOT Goldilocks [Chun et al., S&P'26]: no cooldown, no revisits, no leakage bound. Rule (Goldilocks's
// AMD rule): every 1 ms read APERF/MPERF on one logical CPU per physical core; if ANY busy core runs
// below (requested − 50 MHz) for 5 consecutive samples, step the requested ratio down by 1 on ALL
// logical CPUs. Never step up. Floor = the CPU's min ratio.
// Backend (auto: HWP if IA32_PM_ENABLE 0x770 bit 0 is set):
//   msr: IA32_PERF_CTL 0x199, ratio in bits 15:8 (c220g1; intel_pstate passive).
//   hwp: IA32_HWP_REQUEST 0x774 min=max=R, desired=0, EPP/window kept (c220g5; same write as
//        `hbctl.sh hwp R`, on every logical CPU incl. SMT siblings; set hwp_dynamic_boost=0 first).
// Defaults from MSRs: start -s = 1-core max turbo (0x1AD bits 7:0), floor -f = min ratio (0xCE 47:40),
// base -b = 100 MHz × non-turbo ratio (0xCE 15:8). c220g1: 32/12/2400 (as before); c220g5: 30/8/2200.
//
//   sudo gl_sched -o traj.csv [-p pidfile] [-s R] [-f R] [-b MHz] [-m 50] [-k 5] [-B msr|hwp]
//
// Signals: SIGUSR1 = restart (ratio back to start, counters cleared; used by gl_cold before every
// batch via sike_local HB_GL_RESET_PID); SIGTERM/SIGINT = stop, P-state left as is.
// msr: intel_pstate must be in passive mode (userspace governor), otherwise the kernel rewrites PERF_CTL.
//
// CSV: t_ms,requested_ratio,pkg0_mean_MHz,pkg1_mean_MHz,step_event,reset
//   step_event 1 = step-down at this sample; reset 1 = SIGUSR1 restart at this sample.
//   Logged at full 1 ms resolution for LOG_FULL ms after start/each reset and on every event,
//   otherwise every LOG_EVERY ms (keeps the files small). A core that is idle in a sample
//   (dMPERF < half the period) has no frequency and is skipped (and its counter cleared).
// BUSY RULE (fixed 2026-12-17, c220g5 diagnosis in data/dip-probe-c220g5-1217): a core counts only if it was
// busy ≥ 90% of the REAL time since the previous sample (dMPERF ≥ 0.9·base·elapsed; a lightly busy
// core runs at the C1E exit clock, while a power-capped core under the attack load is ~100% busy), and the daemon's own
// physical core (cpu 0 + SMT sibling) is never judged. The old rule (dMPERF ≥ ½·base·1 ms, own core
// included) let a ~45%-busy core pass when the daemon woke late; on c220g5 that core (cpu 0, half-idle in
// sike_local's single-threaded setup) runs at the C1E exit clock ≈ 0.8 GHz, so gl_warm ratcheted to the
// floor. -O restores the old rule (used for matrix-c220g1-gl-1216, matrix-c220g5-gl-1216, -glwarm-1217).
// On exit prints: GL_EXIT final_ratio steps resets cpu_s wall_s cpu_frac.
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>

#define MSR_PERF_CTL 0x199
#define MSR_HWP_REQUEST 0x774
#define MSR_PM_ENABLE 0x770
#define MSR_PLATFORM_INFO 0xCE
#define MSR_TURBO_RATIO 0x1AD
#define MSR_MPERF 0xE7
#define MSR_APERF 0xE8
#define MAXCPU 512
#define LOG_FULL 300
#define LOG_EVERY 100

static volatile sig_atomic_t stop_flag, reset_flag;
static void on_term(int s) { (void)s; stop_flag = 1; }
static void on_usr1(int s) { (void)s; reset_flag = 1; }

static int ncpu, fd[MAXCPU], hwp;
static int nrep, rep[MAXCPU], rep_pkg[MAXCPU];

static int read_int(const char *path) {
  FILE *f = fopen(path, "r");
  int v = -1;
  if (f) { if (fscanf(f, "%d", &v) != 1) v = -1; fclose(f); }
  return v;
}

static uint64_t rd(int cpu, uint32_t reg) {
  uint64_t v = 0;
  if (pread(fd[cpu], &v, 8, reg) != 8) { perror("rdmsr"); exit(1); }
  return v;
}

static void set_ratio(int r) {
  for (int c = 0; c < ncpu; c++) {
    uint32_t reg = hwp ? MSR_HWP_REQUEST : MSR_PERF_CTL;
    uint64_t v = rd(c, reg);
    v = hwp ? (v & ~0xffffffULL) | ((uint64_t)r << 8) | (uint64_t)r : (v & ~0xff00ULL) | ((uint64_t)r << 8);
    if (pwrite(fd[c], &v, 8, reg) != 8) { perror("wrmsr"); exit(1); }
  }
}

static double now_ms(void) {
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

int main(int argc, char **argv) {
  const char *out = NULL, *pidfile = NULL;
  int start = 0, floor_r = 0, base = 0, margin = 50, consec = 5, o;
  const char *backend = NULL, *tripf = NULL;
  int dry = 0, old_rule = 0;
  while ((o = getopt(argc, argv, "o:p:s:f:b:m:k:B:n:T:O")) != -1) switch (o) {
    case 'O': old_rule = 1; break;
    case 'n': tripf = optarg; dry = 1; break;  // diagnostic dry run: log trips (core, last k samples), never step
    case 'T': tripf = optarg; break;           // log trips the same way, but still step down
    case 'o': out = optarg; break;
    case 'p': pidfile = optarg; break;
    case 's': start = atoi(optarg); break;
    case 'f': floor_r = atoi(optarg); break;
    case 'b': base = atoi(optarg); break;
    case 'm': margin = atoi(optarg); break;
    case 'k': consec = atoi(optarg); break;
    case 'B': backend = optarg; break;
    default: fprintf(stderr, "usage: %s -o traj.csv [-p pidfile] [-s R] [-f R] [-b MHz] [-m 50] [-k 5] [-B msr|hwp]\n", argv[0]); return 2;
  }
  if (!out) { fprintf(stderr, "-o required\n"); return 2; }

  cpu_set_t cs; CPU_ZERO(&cs); CPU_SET(0, &cs);
  if (sched_setaffinity(0, sizeof cs, &cs)) perror("sched_setaffinity");

  ncpu = sysconf(_SC_NPROCESSORS_ONLN);
  if (ncpu > MAXCPU) ncpu = MAXCPU;
  char p[128];
  for (int c = 0; c < ncpu; c++) {
    snprintf(p, sizeof p, "/dev/cpu/%d/msr", c);
    if ((fd[c] = open(p, O_RDWR)) < 0) { perror(p); return 1; }
    snprintf(p, sizeof p, "/sys/devices/system/cpu/cpu%d/topology/thread_siblings_list", c);
    if (read_int(p) == c) {  // first sibling represents the physical core
      snprintf(p, sizeof p, "/sys/devices/system/cpu/cpu%d/topology/physical_package_id", c);
      rep_pkg[nrep] = read_int(p);
      if (!old_rule && c == 0) continue;  // own physical core (daemon pinned to cpu 0): not judged
      rep[nrep++] = c;
    }
  }

  hwp = backend ? !strcmp(backend, "hwp") : (int)(rd(0, MSR_PM_ENABLE) & 1);
  uint64_t pi = rd(0, MSR_PLATFORM_INFO);
  if (!base) base = (int)((pi >> 8) & 0xff) * 100;
  if (!floor_r) floor_r = (int)((pi >> 40) & 0xff);
  if (!start) start = (int)(rd(0, MSR_TURBO_RATIO) & 0xff);
  fprintf(stderr, "gl_sched backend=%s start=%d floor=%d base=%d MHz margin=%d consec=%d cores=%d\n",
          hwp ? "hwp" : "msr", start, floor_r, base, margin, consec, nrep);

  FILE *csv = fopen(out, "w");
  if (!csv) { perror(out); return 1; }
  fprintf(csv, "t_ms,requested_ratio,pkg0_mean_MHz,pkg1_mean_MHz,step_event,reset\n");
  if (pidfile) { FILE *pf = fopen(pidfile, "w"); if (pf) { fprintf(pf, "%d\n", getpid()); fclose(pf); } }

  struct sigaction sa = {0};
  sa.sa_handler = on_term; sigaction(SIGTERM, &sa, NULL); sigaction(SIGINT, &sa, NULL);
  sa.sa_handler = on_usr1; sigaction(SIGUSR1, &sa, NULL);

  int req = start, steps = 0, resets = 0, trips = 0, below[MAXCPU] = {0};
  FILE *tf = tripf ? fopen(tripf, "w") : NULL;
  if (tf) fprintf(tf, "t_ms,cpu,pkg,last_mhz...,last_dt_ms...,last_busy...\n");
  static double hm[MAXCPU][8], hd[MAXCPU][8], hb[MAXCPU][8];
  double tprev = 0;
  uint64_t a0[MAXCPU], m0[MAXCPU];
  set_ratio(req);
  for (int i = 0; i < nrep; i++) { a0[i] = rd(rep[i], MSR_APERF); m0[i] = rd(rep[i], MSR_MPERF); }
  double t0 = now_ms(), t_epoch = 0, t_lastlog = -1e9;
  const uint64_t idle_thr = (uint64_t)base * 1000 / 2;  // MPERF ticks in 1 ms at base clock, halved
  struct timespec next;
  clock_gettime(CLOCK_MONOTONIC, &next);

  while (!stop_flag) {
    next.tv_nsec += 1000000;
    if (next.tv_nsec >= 1000000000) { next.tv_nsec -= 1000000000; next.tv_sec++; }
    while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, NULL) == EINTR && !stop_flag && !reset_flag) {}
    if (stop_flag) break;
    double t = now_ms() - t0, dtms = t - tprev;
    tprev = t;
    int rst = 0, step = 0;
    if (reset_flag) {
      reset_flag = 0; rst = 1; resets++;
      req = start; set_ratio(req); t_epoch = t;
      memset(below, 0, sizeof below);
    }
    double sum[2] = {0, 0}; int cnt[2] = {0, 0}, trip = 0;
    for (int i = 0; i < nrep; i++) {
      uint64_t a = rd(rep[i], MSR_APERF), m = rd(rep[i], MSR_MPERF);
      uint64_t da = a - a0[i], dm = m - m0[i];
      a0[i] = a; m0[i] = m;
      if (old_rule ? dm < idle_thr : dm < (uint64_t)(idle_thr * 1.8 * dtms)) { below[i] = 0; continue; }
      double mhz = (double)base * da / dm;
      for (int j = 7; j > 0; j--) { hm[i][j] = hm[i][j - 1]; hd[i][j] = hd[i][j - 1]; hb[i][j] = hb[i][j - 1]; }
      hm[i][0] = mhz; hd[i][0] = dtms; hb[i][0] = dtms > 0 ? dm / (base * 1000.0 * dtms) : 0;
      int pk = rep_pkg[i] & 1;
      sum[pk] += mhz; cnt[pk]++;
      if (!rst) {
        below[i] = mhz < req * 100 - margin ? below[i] + 1 : 0;
        if (below[i] >= consec) {
          trip = 1;
          if (tf) {
            fprintf(tf, "%.3f,%d,%d", t, rep[i], rep_pkg[i]);
            for (int j = consec - 1; j >= 0; j--) fprintf(tf, ",%.0f", hm[i][j]);
            for (int j = consec - 1; j >= 0; j--) fprintf(tf, ",%.2f", hd[i][j]);
            for (int j = consec - 1; j >= 0; j--) fprintf(tf, ",%.2f", hb[i][j]);
            fprintf(tf, "\n");
          }
        }
      }
    }
    if (trip) trips++;
    if (trip && dry) {
      memset(below, 0, sizeof below);
    } else if (trip && req > floor_r) {
      req--; set_ratio(req); steps++; step = 1;
      memset(below, 0, sizeof below);
    } else if (trip) {
      memset(below, 0, sizeof below);
    }
    if (rst || step || t - t_epoch < LOG_FULL || t - t_lastlog >= LOG_EVERY) {
      fprintf(csv, "%.3f,%d,%.0f,%.0f,%d,%d\n", t, req, cnt[0] ? sum[0] / cnt[0] : NAN,
              cnt[1] ? sum[1] / cnt[1] : NAN, step, rst);
      t_lastlog = t;
    }
  }
  fclose(csv);
  if (tf) fclose(tf);
  struct rusage ru;
  getrusage(RUSAGE_SELF, &ru);
  double cpu_s = ru.ru_utime.tv_sec + ru.ru_utime.tv_usec / 1e6 + ru.ru_stime.tv_sec + ru.ru_stime.tv_usec / 1e6;
  double wall_s = (now_ms() - t0) / 1e3;
  printf("GL_EXIT trips=%d final_ratio=%d steps=%d resets=%d cpu_s=%.3f wall_s=%.3f cpu_frac=%.5f cores=%d backend=%s rule=%s\n", trips, req,
         steps, resets, cpu_s, wall_s, wall_s > 0 ? cpu_s / wall_s : 0, nrep, hwp ? "hwp" : "msr", old_rule ? "old" : "fixed");
  return 0;
}
