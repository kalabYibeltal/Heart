// dip_probe.c — diagnose short per-core frequency dips (c220g5 gl_warm ratchet, 2026-12-17).
// Every 1 ms, for one logical CPU per physical core: APERF/MPERF/TSC → busy fraction and MHz.
// A DIP = core busy ≥ 50% of the ms (dMPERF/dTSC) and MHz < req*100 − 50. For each dip logs:
//   t_ms,cpu,pkg,mhz,busy,perf_limit_reasons(0x64F),therm_status(0x19C),pkg_therm(0x1B1),temp_C,pkg_W_10ms
// plus once per 100 ms a summary line per package (S,...). Reads MSRs of every core like gl_sched does.
//   sudo dip_probe -o dips.csv -r 15 [-c CPU_to_pin_to] [-t seconds]
#include <fcntl.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define MAXC 512
static int fd[MAXC], rep[MAXC], pkg[MAXC], nrep, ncpu, pkgcpu[2] = {-1, -1};
static volatile sig_atomic_t stop;
static void on_term(int s) { (void)s; stop = 1; }
static uint64_t rd(int c, uint32_t r) { uint64_t v = 0; if (pread(fd[c], &v, 8, r) != 8) { perror("rdmsr"); exit(1); } return v; }
static int rint_(const char *p) { FILE *f = fopen(p, "r"); int v = -1; if (f) { if (fscanf(f, "%d", &v) != 1) v = -1; fclose(f); } return v; }
static double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }

int main(int argc, char **argv) {
  const char *out = NULL; int req = 15, pin = 0, secs = 0, o;
  while ((o = getopt(argc, argv, "o:r:c:t:")) != -1) switch (o) {
    case 'o': out = optarg; break; case 'r': req = atoi(optarg); break;
    case 'c': pin = atoi(optarg); break; case 't': secs = atoi(optarg); break; default: return 2; }
  if (!out) return 2;
  cpu_set_t cs; CPU_ZERO(&cs); CPU_SET(pin, &cs); sched_setaffinity(0, sizeof cs, &cs);
  ncpu = sysconf(_SC_NPROCESSORS_ONLN); char p[128];
  for (int c = 0; c < ncpu; c++) {
    snprintf(p, sizeof p, "/dev/cpu/%d/msr", c); if ((fd[c] = open(p, O_RDONLY)) < 0) { perror(p); return 1; }
    snprintf(p, sizeof p, "/sys/devices/system/cpu/cpu%d/topology/thread_siblings_list", c);
    if (rint_(p) == c) {
      snprintf(p, sizeof p, "/sys/devices/system/cpu/cpu%d/topology/physical_package_id", c);
      pkg[nrep] = rint_(p) & 1; if (pkgcpu[pkg[nrep]] < 0) pkgcpu[pkg[nrep]] = c; rep[nrep++] = c;
    }
  }
  int tjmax = (rd(0, 0x1A2) >> 16) & 0xff;
  double eunit = 1.0 / (1 << ((rd(0, 0x606) >> 8) & 0x1f));
  FILE *f = fopen(out, "w");
  fprintf(f, "# req=%d pin=%d tjmax=%d\nkind,t_ms,cpu,pkg,mhz,busy,plr_64f,therm_19c,pkgtherm_1b1,temp_C,pkg_W_10ms\n", req, pin, tjmax);
  signal(SIGTERM, on_term); signal(SIGINT, on_term);
  uint64_t a0[MAXC], m0[MAXC], t0[MAXC], e0[2], ehist[2][10] = {{0}}; double whist[2][10] = {{0}};
  for (int i = 0; i < nrep; i++) { a0[i] = rd(rep[i], 0xE8); m0[i] = rd(rep[i], 0xE7); t0[i] = rd(rep[i], 0x10); }
  for (int k = 0; k < 2; k++) e0[k] = rd(pkgcpu[k], 0x611) & 0xffffffff;
  (void)ehist;
  double T0 = now_ms(); long it = 0; long dips[2] = {0, 0}, busyn[2] = {0, 0};
  double msum[2] = {0, 0}; int mcnt[2] = {0, 0};
  struct timespec nx; clock_gettime(CLOCK_MONOTONIC, &nx);
  while (!stop) {
    nx.tv_nsec += 1000000; if (nx.tv_nsec >= 1000000000) { nx.tv_nsec -= 1000000000; nx.tv_sec++; }
    clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &nx, NULL);
    double t = now_ms() - T0; if (secs && t > secs * 1e3) break;
    double w[2];
    for (int k = 0; k < 2; k++) {  // pkg power, 10 ms running mean
      uint64_t e = rd(pkgcpu[k], 0x611) & 0xffffffff; uint64_t de = (e - e0[k]) & 0xffffffff; e0[k] = e;
      whist[k][it % 10] = de * eunit / 1e-3; w[k] = 0; for (int j = 0; j < 10; j++) w[k] += whist[k][j] / 10;
    }
    for (int i = 0; i < nrep; i++) {
      uint64_t a = rd(rep[i], 0xE8), m = rd(rep[i], 0xE7), ts = rd(rep[i], 0x10);
      uint64_t da = a - a0[i], dm = m - m0[i], dt = ts - t0[i]; a0[i] = a; m0[i] = m; t0[i] = ts;
      double busy = dt ? (double)dm / dt : 0, mhz = dm ? 2200.0 * da / dm : 0;
      if (busy < 0.5) continue;
      int k = pkg[i]; busyn[k]++; msum[k] += mhz; mcnt[k]++;
      if (mhz < req * 100 - 50) {
        dips[k]++;
        uint64_t ts19 = rd(rep[i], 0x19C);
        fprintf(f, "D,%.1f,%d,%d,%.0f,%.2f,0x%llx,0x%llx,0x%llx,%d,%.1f\n", t, rep[i], k, mhz, busy,
                (unsigned long long)rd(rep[i], 0x64F), (unsigned long long)ts19,
                (unsigned long long)rd(pkgcpu[k], 0x1B1), tjmax - (int)((ts19 >> 16) & 0x7f), w[k]);
      }
    }
    if (it % 100 == 0)
      for (int k = 0; k < 2; k++) {
        uint64_t t19 = rd(pkgcpu[k], 0x1B1);
        fprintf(f, "S,%.1f,,%d,%.0f,,,,0x%llx,%d,%.1f\n", t, k, mcnt[k] ? msum[k] / mcnt[k] : 0,
                (unsigned long long)t19, tjmax - (int)((t19 >> 16) & 0x7f), w[k]);
        msum[k] = 0; mcnt[k] = 0;
      }
    it++;
  }
  fclose(f);
  printf("DIPS pkg0=%ld pkg1=%ld busy-core-ms pkg0=%ld pkg1=%ld\n", dips[0], dips[1], busyn[0], busyn[1]);
  return 0;
}
