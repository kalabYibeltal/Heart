CFLAGS := -O2 -Wall -D_GNU_SOURCE
all: pstate_latency dvfs_tau
pstate_latency: pstate_latency.c
	$(CC) $(CFLAGS) -o $@ $<
dvfs_tau: dvfs_tau.c
	$(CC) $(CFLAGS) -mavx2 -pthread -o $@ $<
clean:
	rm -f pstate_latency dvfs_tau
.PHONY: all clean
