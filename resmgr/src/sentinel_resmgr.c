/*
 * Qubro RT-Sentinel - /dev/sentinel resource manager (QNX SDP 8.0)
 *
 * What it does
 *   Registers the path /dev/sentinel in the QNX path space. Any process can
 *   open() and read() it, for example `cat /dev/sentinel`, and gets the latest
 *   telemetry frame (one JSON line) of rt_sentinel_agent.
 *
 * How it works
 *   - A reader thread connects to the agent on 127.0.0.1:9090 (reconnects if the
 *     agent restarts), splits the stream into lines and stores the newest line in
 *     a staging buffer.
 *   - It then calls MsgSendPulse() to the resource manager's own channel.
 *   - The pulse handler (dispatch thread) copies the staging buffer into the
 *     published buffer. Only the dispatch thread reads the published buffer, so
 *     io_read() needs no lock.
 *   - When the agent disconnects the frame is withdrawn, so a read returns an error
 *     line instead of a stale frame.
 *   - io_read() answers each open() with ONE frame; a second read() on the same
 *     descriptor returns 0 bytes (end of file). Read with a buffer of 4096 bytes
 *     or more, otherwise the end of the frame is cut off.
 *
 * Limits
 *   - The agent accepts one TCP client at a time, so while this program runs the
 *     host collector (sentinel_host.py) cannot connect to the same agent.
 *   - Needs root (to register /dev/sentinel).
 *
 * Build: see resmgr/Makefile (qcc). Run: ./sentinel_resmgr [--port N]
 */

#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include <arpa/inet.h>
#include <netinet/in.h>
#include <sys/dispatch.h>
#include <sys/iofunc.h>
#include <sys/neutrino.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/types.h>

#define FRAME_CAP 4096

static int g_port = 9090;
static int g_coid = -1;          /* connection to our own channel, for pulses */
static int g_pulse_code = -1;

/* staging buffer: written by the reader thread, read by the pulse handler */
static pthread_mutex_t g_stage_lock;
static char     g_stage[FRAME_CAP];
static size_t   g_stage_len;

/* published buffer: touched only by the dispatch thread */
static char     g_pub[FRAME_CAP];
static size_t   g_pub_len;
static uint64_t g_pub_count;     /* frames published                           */
static uint64_t g_read_count;    /* frames handed to readers                   */

static resmgr_connect_funcs_t g_connect_funcs;
static resmgr_io_funcs_t      g_io_funcs;
static iofunc_attr_t          g_attr;

/* ---- pulse handler: runs in the dispatch thread ------------------------- */
static int on_pulse(message_context_t *ctp, int code, unsigned flags, void *handle) {
    pthread_mutex_lock(&g_stage_lock);
    memcpy(g_pub, g_stage, g_stage_len);
    g_pub_len = g_stage_len;
    pthread_mutex_unlock(&g_stage_lock);
    g_pub_count++;
    return 0;
}

/* ---- read(): one frame per open ----------------------------------------- */
static int io_read(resmgr_context_t *ctp, io_read_t *msg, void *ocb_arg) {
    iofunc_ocb_t *ocb = (iofunc_ocb_t *)ocb_arg;
    static const char none[] = "{\"v\":1,\"error\":\"no frame (agent not connected)\"}\n";

    int status = iofunc_read_verify(ctp, msg, ocb, NULL);
    if (status != EOK) return status;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE) return ENOSYS;

    if (ocb->offset > 0) {                    /* frame already delivered: EOF */
        _IO_SET_READ_NBYTES(ctp, 0);
        return _RESMGR_NPARTS(0);
    }

    const char *src = g_pub_len ? g_pub : none;
    size_t len = g_pub_len ? g_pub_len : sizeof none - 1;
    size_t nbytes = (size_t)msg->i.nbytes < len ? (size_t)msg->i.nbytes : len;
    if (nbytes == 0) {
        _IO_SET_READ_NBYTES(ctp, 0);
        return _RESMGR_NPARTS(0);
    }

    ocb->offset += (off_t)nbytes;
    g_read_count++;
    SETIOV(&ctp->iov[0], (void *)src, nbytes); /* the dispatch thread replies before it touches g_pub again */
    _IO_SET_READ_NBYTES(ctp, nbytes);
    ocb->attr->flags |= IOFUNC_ATTR_ATIME;
    return _RESMGR_NPARTS(1);
}

/* ---- reader thread: agent TCP stream -> staging buffer -> pulse --------- */
static void publish(const char *line, size_t n) {
    pthread_mutex_lock(&g_stage_lock);
    memcpy(g_stage, line, n);
    g_stage_len = n;                          /* n == 0 withdraws the frame */
    pthread_mutex_unlock(&g_stage_lock);
    if (MsgSendPulse(g_coid, -1, g_pulse_code, 0) == -1)
        fprintf(stderr, "warn: MsgSendPulse: %s\n", strerror(errno));
}

static void *reader_thread(void *arg) {
    (void)arg;
    for (;;) {
        int s = socket(AF_INET, SOCK_STREAM, 0);
        struct sockaddr_in a;
        memset(&a, 0, sizeof a);
        a.sin_family = AF_INET;
        a.sin_port = htons((uint16_t)g_port);
        inet_pton(AF_INET, "127.0.0.1", &a.sin_addr);
        if (s < 0 || connect(s, (struct sockaddr *)&a, sizeof a) < 0) {
            if (s >= 0) close(s);
            sleep(1);
            continue;
        }
        fprintf(stderr, "sentinel_resmgr: connected to agent on 127.0.0.1:%d\n", g_port);

        char line[FRAME_CAP];
        size_t n = 0;
        char buf[1024];
        ssize_t r;
        while ((r = recv(s, buf, sizeof buf, 0)) > 0) {
            for (ssize_t i = 0; i < r; i++) {
                if (buf[i] == '\n') {
                    line[n++] = '\n';
                    publish(line, n);
                    n = 0;
                } else if (n < FRAME_CAP - 2) {
                    line[n++] = buf[i];
                } else {
                    n = 0;                    /* over-long line: drop it */
                }
            }
        }
        close(s);
        publish(line, 0);                     /* do not serve a stale frame */
        fprintf(stderr, "sentinel_resmgr: agent disconnected, retrying\n");
        sleep(1);
    }
    return NULL;
}

/* ---- main ---------------------------------------------------------------- */
int main(int argc, char **argv) {
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--port") && i + 1 < argc) g_port = atoi(argv[++i]);
        else { fprintf(stderr, "usage: %s [--port N]\n", argv[0]); return 2; }
    }

    pthread_mutexattr_t ma;
    pthread_mutexattr_init(&ma);
    pthread_mutexattr_setprotocol(&ma, PTHREAD_PRIO_INHERIT);
    pthread_mutex_init(&g_stage_lock, &ma);

    dispatch_t *dpp = dispatch_create();
    if (dpp == NULL) { perror("dispatch_create"); return 1; }

    resmgr_attr_t rattr;
    memset(&rattr, 0, sizeof rattr);
    rattr.nparts_max = 1;
    rattr.msg_max_size = 2048;

    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &g_connect_funcs, _RESMGR_IO_NFUNCS, &g_io_funcs);
    g_io_funcs.read = io_read;
    iofunc_attr_init(&g_attr, S_IFCHR | 0444, NULL, NULL);

    if (resmgr_attach(dpp, &rattr, "/dev/sentinel", _FTYPE_ANY, 0,
                      &g_connect_funcs, &g_io_funcs, &g_attr) == -1) {
        perror("resmgr_attach /dev/sentinel (run as root?)");
        return 1;
    }

    g_pulse_code = pulse_attach(dpp, MSG_FLAG_ALLOC_PULSE, 0, on_pulse, NULL);
    if (g_pulse_code == -1) { perror("pulse_attach"); return 1; }

    g_coid = message_connect(dpp, MSG_FLAG_SIDE_CHANNEL);
    if (g_coid == -1) { perror("message_connect"); return 1; }

    pthread_t t;
    if (pthread_create(&t, NULL, reader_thread, NULL) != 0) { perror("pthread_create"); return 1; }

    fprintf(stderr, "sentinel_resmgr: /dev/sentinel registered (agent port %d, pulse code %d)\n",
            g_port, g_pulse_code);

    dispatch_context_t *ctp = dispatch_context_alloc(dpp);
    if (ctp == NULL) { perror("dispatch_context_alloc"); return 1; }
    for (;;) {
        ctp = dispatch_block(ctp);
        if (ctp == NULL) { perror("dispatch_block"); return 1; }
        dispatch_handler(ctp);
    }
    return 0;
}
