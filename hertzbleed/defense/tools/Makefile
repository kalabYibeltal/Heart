CFLAGS := -O2 -Wall -Wextra -D_GNU_SOURCE
all: gl_sched
gl_sched: gl_sched.c
	$(CC) $(CFLAGS) -o $@ $< -lm
clean:
	rm -f gl_sched
.PHONY: all clean
