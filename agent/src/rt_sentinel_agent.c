/*
 * Qubro RT-Sentinel - QNX SDP 8.0 target agent (MVP)
 *
 * What it does
 *   1. A high-priority SCHED_FIFO "sampler" thread wakes every --period-us
 *      (default 2000 us) and measures, using ClockCycles():
 *        - period jitter : |actual wake-to-wake time - nominal period|
 *        - response time : wake -> work done (includes any mutex blocking)
 *        - missed periods
 *   2. A mid-high priority "emitter" (main thread) snapshots the window every
 *      50 ms and streams ONE JSON object per line over TCP (default port 9090).
 *      Frame also carries scheduling info (SchedGet) and per-thread state read
 *      from /proc/self/as via devctl().
 *   3. --stress-test spawns a classic priority-inversion scenario:
 *        low(10) holds mutex  <-  sampler(50) needs it  <-  hog(30) preempts low
 *      Use --pi to switch the mutex to PTHREAD_PRIO_INHERIT and show the fix.
 *
 * Build: see agent/Makefile (qcc). Run:  ./rt_sentinel_agent [--stress-test] [--pi]
 *
 * NOTE: needs root (or PROCMGR_AID_SCHEDULE) to use SCHED_FIFO. Verified on a
 *       QNX 8.0 QEMU guest only (see bench/RESULTS.md); real hardware not tested.
 */

#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <pthread.h>
#include <sched.h>
#include <semaphore.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include <arpa/inet.h>
#include <devctl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/neutrino.h>
#include <sys/procfs.h>
#include <sys/socket.h>
#include <sys/syspage.h>
#include <sys/types.h>

/* ---- tunables -------------------------------------------------------- */
#define PRIO_SAMPLER   50
#define PRIO_EMITTER   40
#define PRIO_HOG       30
#define PRIO_LOW       10
#define EMIT_PERIOD_MS 50
#define MAX_THREADS    16
#define FRAME_CAP      4096

/* ---- globals --------------------------------------------------------- */
static volatile sig_atomic_t g_run = 1;
static uint64_t g_cps;                 /* ClockCycles() per second          */
/* Default period = 2 x the 1 ms clock tick measured on the QNX 8.0 QEMU image
 * (tickprobe: ClockPeriod = 1,000,000 ns). A period equal to one tick makes
 * wake-ups collide with tick boundaries; see docs/evidence/tickprobe-qemu.txt. */
static long     g_period_us = 2000;
static long     g_tick_us = 0;         /* clock tick in us, 0 = unknown     */
static int      g_port = 9090;
static bool     g_stress = false;
static bool     g_pi = false;
static int      g_procfd = -1;
static sem_t    g_hog_go;              /* low -> hog: "I hold the lock now" */

static int g_sampler_policy, g_sampler_prio;

typedef struct {
    uint32_t n, missed;
    double jit_min, jit_sum, jit_max;
    double resp_sum, resp_max;
} window_t;

static window_t        g_win;
static pthread_mutex_t g_win_lock;     /* protects g_win (PRIO_INHERIT)     */
static pthread_mutex_t g_res;          /* contended resource for stress     */

/* ---- helpers --------------------------------------------------------- */
static void on_signal(int s) { (void)s; g_run = 0; }

static double cyc_to_us(uint64_t c) { return (double)c * 1e6 / (double)g_cps; }

static void win_reset(window_t *w) {
    memset(w, 0, sizeof *w);
    w->jit_min = 1e18;
}

static void ts_add_ns(struct timespec *t, int64_t ns) {
    t->tv_sec += ns / 1000000000LL;
    t->tv_nsec += ns % 1000000000LL;
    if (t->tv_nsec >= 1000000000L) { t->tv_nsec -= 1000000000L; t->tv_sec++; }
}

static int64_t ts_diff_ns(const struct timespec *a, const struct timespec *b) {
    return (int64_t)(a->tv_sec - b->tv_sec) * 1000000000LL + (a->tv_nsec - b->tv_nsec);
}

static void spin_us(double us) {       /* busy-wait using the cycle counter */
    uint64_t start = ClockCycles();
    uint64_t need = (uint64_t)(us * (double)g_cps / 1e6);
    while (ClockCycles() - start < need) { /* burn CPU */ }
}

/* Busy-wait like spin_us(), but also count interruptions: any jump of the cycle
 * counter larger than ~100 us between two reads means this thread was descheduled
 * (preempted by a higher-priority thread on the same CPU). Diagnostic only. */
static void spin_us_gaps(double us, int *gaps, double *maxgap_us) {
    uint64_t start = ClockCycles(), prev = start;
    uint64_t need = (uint64_t)(us * (double)g_cps / 1e6);
    uint64_t lim = (uint64_t)(100.0 * (double)g_cps / 1e6);
    for (;;) {
        uint64_t now = ClockCycles();
        if (now - prev > lim) {
            (*gaps)++;
            double g = (double)(now - prev) * 1e6 / (double)g_cps;
            if (g > *maxgap_us) *maxgap_us = g;
        }
        prev = now;
        if (now - start >= need) break;
    }
}

static void set_rt(int prio, const char *who) {
    struct sched_param sp;
    memset(&sp, 0, sizeof sp);
    sp.sched_priority = prio;
    int rc = pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp);
    if (rc != EOK)
        fprintf(stderr, "warn: %s: SCHED_FIFO/%d failed: %s (run as root?)\n",
                who, prio, strerror(rc));
}

static void pin_cpu0(const char *who) { /* force single-core contention     */
    if (ThreadCtl(_NTO_TCTL_RUNMASK, (void *)1) == -1)
        fprintf(stderr, "warn: %s: runmask failed: %s\n", who, strerror(errno));
}

static const char *pol_name(int p) {
    switch (p) {
    case SCHED_FIFO:     return "FIFO";
    case SCHED_RR:       return "RR";
    case SCHED_OTHER:    return "OTHER";
    case SCHED_SPORADIC: return "SPORADIC";
    default:             return "?";
    }
}

/* ---- threads --------------------------------------------------------- */
static void *sampler_thread(void *arg) {
    (void)arg;
    set_rt(PRIO_SAMPLER, "sampler");
    if (g_stress) pin_cpu0("sampler");

    struct sched_param sp;
    g_sampler_policy = SchedGet(0, 0, &sp);
    g_sampler_prio = sp.sched_priority;

    const int64_t pns = (int64_t)g_period_us * 1000LL;
    struct timespec next, now;
    clock_gettime(CLOCK_MONOTONIC, &next);
    uint64_t prev = ClockCycles();

    while (g_run) {
        ts_add_ns(&next, pns);
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, NULL);
        uint64_t wake = ClockCycles();

        if (g_stress) {                /* contend with the low-prio holder  */
            pthread_mutex_lock(&g_res);
            pthread_mutex_unlock(&g_res);
        }
        uint64_t done = ClockCycles();

        double jit = fabs(cyc_to_us(wake - prev) - (double)g_period_us);
        double resp = cyc_to_us(done - wake);
        prev = wake;

        uint32_t missed = 0;
        clock_gettime(CLOCK_MONOTONIC, &now);
        while (ts_diff_ns(&now, &next) >= pns) { ts_add_ns(&next, pns); missed++; }

        pthread_mutex_lock(&g_win_lock);
        g_win.n++;
        g_win.missed += missed;
        g_win.jit_sum += jit;
        if (jit < g_win.jit_min) g_win.jit_min = jit;
        if (jit > g_win.jit_max) g_win.jit_max = jit;
        g_win.resp_sum += resp;
        if (resp > g_win.resp_max) g_win.resp_max = resp;
        pthread_mutex_unlock(&g_win_lock);
    }
    return NULL;
}

static void *low_thread(void *arg) {   /* holds the resource, low priority  */
    (void)arg;
    set_rt(PRIO_LOW, "low");
    pin_cpu0("low");
    int diag_left = 6;
    while (g_run) {
        pthread_mutex_lock(&g_res);
        uint64_t t_lock = ClockCycles();
        /* v1.2: release the hog only AFTER the lock is held, so the hog always
         * preempts the lock holder (deterministic inversion, no timing luck). */
        sem_post(&g_hog_go);
        int gaps = 0; double maxgap = 0;
        spin_us_gaps(1500, &gaps, &maxgap);
        struct sched_param dsp;
        int pol = SchedGet(0, 0, &dsp);
        spin_us_gaps(1500, &gaps, &maxgap);   /* critical section: 3 ms of CPU */
        uint64_t t_done = ClockCycles();
        pthread_mutex_unlock(&g_res);
        if (diag_left > 0) {
            fprintf(stderr, "diag: low: prio_in_lock=%d policy=%d hold_wall_us=%.0f "
                    "interruptions=%d max_gap_us=%.0f\n", dsp.sched_priority, pol,
                    (double)(t_done - t_lock) * 1e6 / (double)g_cps, gaps, maxgap);
            diag_left--;
        }
        usleep(50000);                 /* idle so each episode is separate  */
    }
    return NULL;
}

static void *hog_thread(void *arg) {   /* medium-priority CPU hog           */
    (void)arg;
    set_rt(PRIO_HOG, "hog");
    pin_cpu0("hog");
    int diag_left = 6;
    while (g_run) {
        sem_wait(&g_hog_go);           /* starts when low holds the lock    */
        uint64_t t0 = ClockCycles();
        int gaps = 0; double maxgap = 0;
        spin_us_gaps(20000, &gaps, &maxgap);   /* 20 ms of CPU, higher than low */
        if (diag_left > 0) {
            fprintf(stderr, "diag: hog: ran_wall_us=%.0f interruptions=%d max_gap_us=%.0f\n",
                    (double)(ClockCycles() - t0) * 1e6 / (double)g_cps, gaps, maxgap);
            diag_left--;
        }
    }
    return NULL;
}

/* ---- frame building -------------------------------------------------- */
static void append(char *buf, size_t *len, size_t cap, const char *fmt, ...) {
    if (*len >= cap) return;
    va_list ap;
    va_start(ap, fmt);
    int r = vsnprintf(buf + *len, cap - *len, fmt, ap);
    va_end(ap);
    if (r > 0) *len = (*len + (size_t)r < cap) ? *len + (size_t)r : cap;
}

static size_t build_frame(char *buf, size_t cap, uint64_t seq, const window_t *w) {
    size_t len = 0;
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    uint64_t mono_ns = (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;

    double jmin = w->n ? w->jit_min : 0.0;
    double javg = w->n ? w->jit_sum / w->n : 0.0;
    double ravg = w->n ? w->resp_sum / w->n : 0.0;

    append(buf, &len, cap,
        "{\"v\":1,\"seq\":%llu,\"mono_ns\":%llu,\"cycles\":%llu,\"cps\":%llu,"
        "\"period_us\":%ld,\"tick_us\":%ld,\"stress\":%s,\"pi\":%s,\"n\":%u,\"missed\":%u,"
        "\"jitter_us\":{\"min\":%.2f,\"avg\":%.2f,\"max\":%.2f},"
        "\"resp_us\":{\"avg\":%.2f,\"max\":%.2f},"
        "\"sched\":{\"policy\":\"%s\",\"prio\":%d},",
        (unsigned long long)seq, (unsigned long long)mono_ns,
        (unsigned long long)ClockCycles(), (unsigned long long)g_cps,
        g_period_us, g_tick_us, g_stress ? "true" : "false", g_pi ? "true" : "false",
        w->n, w->missed, jmin, javg, w->jit_max, ravg, w->resp_max,
        pol_name(g_sampler_policy), g_sampler_prio);

    /* process info from procnto: /proc/self/as + DCMD_PROC_INFO */
    procfs_info info;
    if (g_procfd >= 0 &&
        devctl(g_procfd, DCMD_PROC_INFO, &info, sizeof info, NULL) == EOK) {
        append(buf, &len, cap,
            "\"proc\":{\"pid\":%d,\"threads\":%d,\"utime_ns\":%llu,\"stime_ns\":%llu},",
            (int)info.pid, (int)info.num_threads,
            (unsigned long long)info.utime, (unsigned long long)info.stime);
    } else {
        append(buf, &len, cap, "\"proc\":null,");
    }

    /* per-thread priority/policy/state: DCMD_PROC_TIDSTATUS */
    append(buf, &len, cap, "\"threads\":[");
    int count = 0;
    procfs_status st;
    int next_tid = 1;
    while (g_procfd >= 0 && count < MAX_THREADS) {
        memset(&st, 0, sizeof st);
        st.tid = next_tid;
        if (devctl(g_procfd, DCMD_PROC_TIDSTATUS, &st, sizeof st, NULL) != EOK) break;
        append(buf, &len, cap,
            "%s{\"tid\":%d,\"prio\":%d,\"policy\":\"%s\",\"state\":%d}",
            count ? "," : "", (int)st.tid, (int)st.priority,
            pol_name((int)st.policy), (int)st.state);
        count++;
        next_tid = (int)st.tid + 1;
    }
    append(buf, &len, cap, "]}\n");
    return len;
}

/* ---- networking ------------------------------------------------------ */
static int listen_socket(int port) {
    int s = socket(AF_INET, SOCK_STREAM, 0);
    if (s < 0) { perror("socket"); return -1; }
    int one = 1;
    setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    struct sockaddr_in a;
    memset(&a, 0, sizeof a);
    a.sin_family = AF_INET;
    a.sin_addr.s_addr = htonl(INADDR_ANY);
    a.sin_port = htons((uint16_t)port);
    if (bind(s, (struct sockaddr *)&a, sizeof a) < 0 || listen(s, 1) < 0) {
        perror("bind/listen");
        close(s);
        return -1;
    }
    return s;
}

static bool send_all(int fd, const char *p, size_t n) {
    while (n) {
        ssize_t r = send(fd, p, n, 0);
        if (r < 0) { if (errno == EINTR) continue; return false; }
        p += r; n -= (size_t)r;
    }
    return true;
}

/* ---- main ------------------------------------------------------------ */
static void usage(const char *a0) {
    fprintf(stderr,
        "usage: %s [--port N] [--period-us N (default 2000)] [--stress-test] [--pi]\n"
        "  --stress-test  priority-inversion scenario (low/hog/sampler threads)\n"
        "  --pi           use PTHREAD_PRIO_INHERIT on the contended mutex\n", a0);
}

int main(int argc, char **argv) {
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--port") && i + 1 < argc) g_port = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--period-us") && i + 1 < argc) g_period_us = atol(argv[++i]);
        else if (!strcmp(argv[i], "--stress-test")) g_stress = true;
        else if (!strcmp(argv[i], "--pi")) g_pi = true;
        else { usage(argv[0]); return 2; }
    }
    if (g_period_us < 100) { fprintf(stderr, "period too small\n"); return 2; }

    signal(SIGINT, on_signal);
    signal(SIGTERM, on_signal);
    signal(SIGPIPE, SIG_IGN);

    g_cps = SYSPAGE_ENTRY(qtime)->cycles_per_sec;
    if (g_cps == 0) { fprintf(stderr, "cycles_per_sec == 0\n"); return 1; }

    /* Timers on this system expire on clock-tick boundaries, so a period below
     * about 2 ticks is quantised. Read the tick (read-only; QNX 8.0 ignores 'new'). */
    struct _clockperiod cp;
    if (ClockPeriod(CLOCK_MONOTONIC, NULL, &cp, 0) == 0) g_tick_us = (long)(cp.nsec / 1000);
    else fprintf(stderr, "warn: ClockPeriod: %s\n", strerror(errno));
    if (g_tick_us > 0 && g_period_us < 2 * g_tick_us)
        fprintf(stderr, "warn: period %ld us < 2 x clock tick (%ld us): wake-ups are quantised "
                "to the tick, expect up to one tick of jitter and skipped periods\n",
                g_period_us, g_tick_us);

    g_procfd = open("/proc/self/as", O_RDONLY);
    if (g_procfd < 0) fprintf(stderr, "warn: open /proc/self/as: %s\n", strerror(errno));

    pthread_mutexattr_t ma;
    pthread_mutexattr_init(&ma);
    pthread_mutexattr_setprotocol(&ma, PTHREAD_PRIO_INHERIT);
    pthread_mutex_init(&g_win_lock, &ma);

    pthread_mutexattr_t ra;
    pthread_mutexattr_init(&ra);
    /* Explicit protocol so the demo is deterministic. The PRIO_NONE read-back was
     * checked on QNX 8.0 QEMU (docs/evidence/priority-inversion-diag-qemu.txt). */
    int rc = pthread_mutexattr_setprotocol(&ra, g_pi ? PTHREAD_PRIO_INHERIT : PTHREAD_PRIO_NONE);
    if (rc != EOK) fprintf(stderr, "warn: setprotocol: %s\n", strerror(rc));
    pthread_mutex_init(&g_res, &ra);
    {
        int got = -1;
        pthread_mutexattr_getprotocol(&ra, &got);
        fprintf(stderr, "diag: requested protocol %s, attr readback %d (INHERIT=%d NONE=%d PROTECT=%d)\n",
                g_pi ? "INHERIT" : "NONE", got, PTHREAD_PRIO_INHERIT, PTHREAD_PRIO_NONE, PTHREAD_PRIO_PROTECT);
    }

    win_reset(&g_win);

    sem_init(&g_hog_go, 0, 0);
    pthread_t t_s, t_l, t_h;
    pthread_create(&t_s, NULL, sampler_thread, NULL);
    if (g_stress) {
        pthread_create(&t_l, NULL, low_thread, NULL);
        pthread_create(&t_h, NULL, hog_thread, NULL);
    }

    set_rt(PRIO_EMITTER, "emitter");
    int ls = listen_socket(g_port);
    if (ls < 0) return 1;
    fprintf(stderr, "rt_sentinel_agent: cps=%llu period=%ldus tick=%ldus port=%d stress=%d pi=%d\n",
            (unsigned long long)g_cps, g_period_us, g_tick_us, g_port, g_stress, g_pi);

    uint64_t seq = 0;
    char frame[FRAME_CAP];

    while (g_run) {
        int c = accept(ls, NULL, NULL);
        if (c < 0) { if (errno == EINTR) continue; perror("accept"); break; }
        int one = 1;
        setsockopt(c, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
        fprintf(stderr, "client connected\n");

        pthread_mutex_lock(&g_win_lock);
        win_reset(&g_win);
        pthread_mutex_unlock(&g_win_lock);

        struct timespec next;
        clock_gettime(CLOCK_MONOTONIC, &next);
        while (g_run) {
            ts_add_ns(&next, (int64_t)EMIT_PERIOD_MS * 1000000LL);
            clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, NULL);

            window_t snap;
            pthread_mutex_lock(&g_win_lock);
            snap = g_win;
            win_reset(&g_win);
            pthread_mutex_unlock(&g_win_lock);

            size_t n = build_frame(frame, sizeof frame, seq++, &snap);
            if (!send_all(c, frame, n)) break;
        }
        close(c);
        fprintf(stderr, "client disconnected\n");
    }

    g_run = 0;
    pthread_join(t_s, NULL);
    close(ls);
    return 0;
}
