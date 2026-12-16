Goldilocks-style scheduler pilot (defense/tools/gl_sched.c), c220g1 node0.kalab-331701, 2026-12-16.
PL1 35 W/pkg, intel_pstate passive+userspace, daemon from ratio 32, then
`timeout 90 sike_local 0 1 2 300 1000` (flip 0, ~16 s single-thread setup, then attack batches). 3 repeats.
Files: gl_traj_pilot_N.csv (t_ms,requested_ratio,pkg0_mean_MHz,pkg1_mean_MHz,step_event,reset),
gl_exit_N.txt (final ratio, steps, daemon CPU time), sike_local_N.txt (SET UP + ALL_DURATION lines).
Result: converged ratio 16 in 3/3 (expected 19); 10 step-downs 26→16 within ~50 ms of attack start
(5 ms apart, faster than the RAPL/DVFS response τ of tens of ms ⇒ overshoots below f_cap ≈ 1.8 GHz);
steps 32→26 happen during setup (turbo-bin limits, not the power cap). Daemon CPU 19.5% of one CPU.
