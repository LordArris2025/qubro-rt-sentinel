/*
 * tickprobe - how long does a short sleep REALLY take on this target?
 *
 * Why: rt_sentinel_agent asks for a 1000 us period but the first QEMU run showed
 * ~25 wake-ups per 50 ms (about 2 ms apart). This probe measures the timer
 * behaviour directly so we fix the right thing instead of guessing.
 *
 * Build (QNX):  qcc -Vgcc_ntox86_64 -std=gnu11 -O2 -Wall tickprobe.c -o tickprobe
 * Run (guest):  ./tickprobe            (as root, so SCHED_FIFO works)
 * It also compiles on Linux (gcc) for a syntax check; numbers there mean nothing for QNX.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#ifdef __QNXNTO__
#include <sys/neutrino.h>
#include <sys/syspage.h>
static uint64_t g_cps;
static double now_us(void) { return (double)ClockCycles() * 1e6 / (double)g_cps; }
#else
static double now_us(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec * 1e6 + (double)t.tv_nsec / 1e3;
}
#endif

typedef struct { double min, max, sum; int n; } stat_t;

static void st_init(stat_t *s) { s->min = 1e18; s->max = 0; s->sum = 0; s->n = 0; }
static void st_add(stat_t *s, double v) {
    if (v < s->min) s->min = v;
    if (v > s->max) s->max = v;
    s->sum += v;
    s->n++;
}
static void st_print(const char *label, const stat_t *s) {
    printf("  %-22s n=%-4d min=%8.1f  avg=%8.1f  max=%8.1f us\n", label, s->n, s->min,
           s->n ? s->sum / s->n : 0.0, s->max);
}

static void ts_add_ns(struct timespec *t, long ns) {
    t->tv_nsec += ns;
    while (t->tv_nsec >= 1000000000L) { t->tv_nsec -= 1000000000L; t->tv_sec++; }
}

int main(void) {
#ifdef __QNXNTO__
    g_cps = SYSPAGE_ENTRY(qtime)->cycles_per_sec;
    printf("platform: QNX, cycles_per_sec=%llu\n", (unsigned long long)g_cps);
    struct _clockperiod cp;
    if (ClockPeriod(CLOCK_MONOTONIC, NULL, &cp, 0) == 0)
        printf("ClockPeriod(CLOCK_MONOTONIC): %u ns\n", (unsigned)cp.nsec);
    else
        printf("ClockPeriod() read failed: %s\n", strerror(errno));
#else
    printf("platform: NOT QNX (syntax check only)\n");
#endif
    struct timespec res;
    if (clock_getres(CLOCK_MONOTONIC, &res) == 0)
        printf("clock_getres(CLOCK_MONOTONIC): %ld ns\n", res.tv_nsec + res.tv_sec * 1000000000L);

    struct sched_param sp;
    memset(&sp, 0, sizeof sp);
    sp.sched_priority = 50;
    int rc = pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp);
    printf("SCHED_FIFO/50: %s\n\n", rc == 0 ? "ok" : strerror(rc));

    /* Test 1: relative sleeps of different lengths */
    printf("Test 1: relative clock_nanosleep (actual time slept vs requested)\n");
    const int req_us[] = {50, 100, 250, 500, 1000, 2000};
    for (unsigned i = 0; i < sizeof req_us / sizeof req_us[0]; i++) {
        stat_t s;
        st_init(&s);
        for (int k = 0; k < 200; k++) {
            struct timespec rq = {0, req_us[i] * 1000L};
            double a = now_us();
            clock_nanosleep(CLOCK_MONOTONIC, 0, &rq, NULL);
            st_add(&s, now_us() - a);
        }
        char lab[32];
        snprintf(lab, sizeof lab, "request %d us", req_us[i]);
        st_print(lab, &s);
    }

    /* Test 2: periodic absolute wake-ups, the same pattern the agent uses */
    printf("\nTest 2: periodic TIMER_ABSTIME wake-to-wake interval\n");
    const int per_us[] = {500, 1000, 2000};
    for (unsigned i = 0; i < sizeof per_us / sizeof per_us[0]; i++) {
        stat_t s;
        st_init(&s);
        struct timespec next;
        clock_gettime(CLOCK_MONOTONIC, &next);
        double prev = 0;
        double t0 = now_us();
        int wakes = 0;
        while (now_us() - t0 < 1e6) { /* about 1 second per period */
            ts_add_ns(&next, per_us[i] * 1000L);
            clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, NULL);
            double w = now_us();
            if (prev > 0) st_add(&s, w - prev);
            prev = w;
            wakes++;
        }
        char lab[32];
        snprintf(lab, sizeof lab, "period %d us", per_us[i]);
        st_print(lab, &s);
        printf("  %-22s %d wake-ups in ~1 s (ideal %d)\n", "", wakes, 1000000 / per_us[i]);
    }

    printf("\nPaste this whole output into your notes.\n");
    return 0;
}
