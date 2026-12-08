Phase 0.2 per-core P-state check, c220g1 (2x E5-2630 v3 Haswell-EP, no HWP), 2026-12-08.
intel_pstate passive+userspace; IA32_PERF_CTL written on cpu2+18 (one core) and cpu4+20
(another core, same package 0); every other CPU at ratio 12. Both cpu2 and cpu4 busy (spin loop),
turbostat 2 s. RESULT: per-core P-state domains exist: 1200 MHz and 3156 MHz at the same time on one
package (contrast: i5-8250U client part = one shared domain). Ratio requests above base (24)
give opportunistic max turbo (req 28 -> 3163 MHz).
