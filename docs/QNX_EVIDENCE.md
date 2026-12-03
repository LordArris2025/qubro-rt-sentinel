# QNX evidence: APIs, files and functions

Every QNX-specific API and tool used by the project, where it is, and what shows that it ran on QNX 8.0. All runs were on the QNX 8.0 Quick Start image under QEMU/KVM (x86_64, 8 vCPUs, 1 ms clock tick). **VERIFIED** = ran on the guest and the evidence file is in this repository. Function names refer to [agent/src/rt_sentinel_agent.c](../agent/src/rt_sentinel_agent.c) unless stated.

## APIs used by the target agent

| QNX API / feature | Function | Purpose | Status | Evidence |
|---|---|---|---|---|
| `ClockCycles()` (`<sys/neutrino.h>`) | `sampler_thread`, `spin_us_gaps`, `low_thread`, `hog_thread`, `build_frame` | Cycle-accurate timing of jitter, response time and lock hold time | VERIFIED | [../bench/RESULTS.md](../bench/RESULTS.md), [evidence/priority-inversion-diag-qemu.txt](evidence/priority-inversion-diag-qemu.txt) |
| `SYSPAGE_ENTRY(qtime)->cycles_per_sec` (`<sys/syspage.h>`) | `main` | Convert cycles to microseconds | VERIFIED | field `cps` in every frame of `bench/runs/*.jsonl` |
| `ClockPeriod()` | `main`; [agent/tools/tickprobe.c](../agent/tools/tickprobe.c) | Read the clock tick (1 ms on this image) | VERIFIED | [evidence/tickprobe-qemu.txt](evidence/tickprobe-qemu.txt), field `tick_us` in frames |
| `SchedGet()` | `sampler_thread`, `low_thread` | Policy and priority of the sampler; priority seen inside the lock | VERIFIED | `prio_in_lock=10 policy=1` in [evidence/priority-inversion-diag-qemu.txt](evidence/priority-inversion-diag-qemu.txt) |
| `pthread_setschedparam()` with `SCHED_FIFO` | `set_rt` | Real-time priorities 50 / 40 / 30 / 10 | VERIFIED | `threads` field of the frames lists `FIFO` with prio 40, 50, 10, 30 |
| `ThreadCtl(_NTO_TCTL_RUNMASK, ...)` | `pin_cpu0` | Pin stress threads and sampler to CPU 0 so the inversion repeats | VERIFIED | all agent events in the traces are on `CPU:00` ([evidence/trace-excerpt-nopi-qemu.txt](evidence/trace-excerpt-nopi-qemu.txt)) |
| `devctl()` with `DCMD_PROC_INFO` on `/proc/self/as` | `build_frame` | Process id, thread count, user and system time from `procnto` | VERIFIED | field `proc` in the frames |
| `devctl()` with `DCMD_PROC_TIDSTATUS` on `/proc/self/as` | `build_frame` | Per-thread priority, policy and state | VERIFIED | field `threads` in the frames; with PI thread 3 reports priority 10 to 50 ([../bench/REPEATS.md](../bench/REPEATS.md)) |
| `pthread_mutexattr_setprotocol()` (`PTHREAD_PRIO_NONE` / `PTHREAD_PRIO_INHERIT`) and `pthread_mutexattr_getprotocol()` | `main` | Create the inversion, then fix it with priority inheritance (`--pi`); read-back proves the protocol | VERIFIED | `attr readback 1` (NONE) and `attr readback 0` (INHERIT) in [evidence/priority-inversion-diag-qemu.txt](evidence/priority-inversion-diag-qemu.txt) |
| `pthread_mutex_lock()` / `pthread_mutex_unlock()` on `g_res` | `sampler_thread`, `low_thread` | The contended lock; appears as `SYNC_MUTEX_LOCK` / `SYNC_MUTEX_UNLOCK` kernel calls | VERIFIED | [evidence/trace-excerpt-nopi-qemu.txt](evidence/trace-excerpt-nopi-qemu.txt), [evidence/trace-excerpt-pi-qemu.txt](evidence/trace-excerpt-pi-qemu.txt) |
| `clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME)` | `sampler_thread`, `main` | Drift-free periodic wake-ups | VERIFIED | `n` and `missed` fields in the frames; [evidence/tickprobe-qemu.txt](evidence/tickprobe-qemu.txt) |
| POSIX semaphore `sem_init` / `sem_post` / `sem_wait` | `main`, `low_thread`, `hog_thread` | Release the hog only after the lock is taken | VERIFIED | `THSEM` events in the trace excerpts |

## APIs used by the resource manager

All in [resmgr/src/sentinel_resmgr.c](../resmgr/src/sentinel_resmgr.c). Evidence for every row: [evidence/resmgr-qemu.txt](evidence/resmgr-qemu.txt) (output of `scripts/resmgr_demo.sh` on the QNX 8.0 QEMU guest).

| QNX API / feature | Function | Purpose | Status | What the evidence shows |
|---|---|---|---|---|
| `dispatch_create()`, `dispatch_context_alloc()`, `dispatch_block()`, `dispatch_handler()` | `main` | Message loop of the resource manager | VERIFIED | `pidin`: thread 1 in `RECEIVE`, serving reads |
| `resmgr_attach()` with `iofunc_func_init()` and `iofunc_attr_init()` (`S_IFCHR`, mode 0444) | `main` | Register the path `/dev/sentinel` | VERIFIED | `ls -l` shows `cr--r--r--`; the entry is gone after the process ends |
| `iofunc_read_verify()`, `SETIOV`, `_IO_SET_READ_NBYTES` | `io_read` | Answer `read()` with the latest frame | VERIFIED | `cat /dev/sentinel` prints JSON frames |
| `pulse_attach()` (`MSG_FLAG_ALLOC_PULSE`), `message_connect()` (`MSG_FLAG_SIDE_CHANNEL`), `MsgSendPulse()` | `main`, `publish`, `on_pulse` | The reader thread tells the dispatch thread that a new frame is ready | VERIFIED | `seq` rises from 60 to 81 in one second; after a reconnect it restarts |
| `pthread_mutexattr_setprotocol(PTHREAD_PRIO_INHERIT)` | `main` | Staging-buffer mutex uses priority inheritance | Written; no separate evidence | none |

## QNX tools used

| Tool | Where it runs | Purpose | Status | Evidence |
|---|---|---|---|---|
| `qcc` (variant `gcc_ntox86_64`) | host | Cross-compile the agent | VERIFIED | [evidence/host-build.txt](evidence/host-build.txt) (target list, ELF with interpreter `/usr/lib/ldqnx-64.so.2`, md5) |
| `mkqnximage --run` | host | Build and boot the QNX 8.0 QEMU image | VERIFIED | [../README.md](../README.md) "Build and run" |
| `tracelogger -s 3 -f FILE.kev` | guest | Record kernel events for 3 seconds | VERIFIED | [evidence/TRACE_NOTES.md](evidence/TRACE_NOTES.md) |
| `traceprinter -f FILE.kev` | host (SDP) | Decode the trace to text | VERIFIED | [evidence/TRACE_NOTES.md](evidence/TRACE_NOTES.md), trace excerpts |
| `pidin` | guest | Process and thread states, used to find the agent pid | VERIFIED | [evidence/guest-qemu.txt](evidence/guest-qemu.txt) (base priorities 40, 50, 10, 30 of the four threads) |

## QNX kernel events used by the analyzer

`THRUNNING`, `THREADY`, `THMUTEX`, `THSEM`, `THNANOSLEEP`, `KER_CALL` / `KER_EXIT` for `SYNC_MUTEX_LOCK` and `SYNC_MUTEX_UNLOCK`, and the header field `TRACE_CYCLES_PER_SEC`. They are read in [host/analyzer/trace_analyzer.py](../host/analyzer/trace_analyzer.py) (`parse_trace`, `analyze`). Results: [evidence/analyzer-nopi-qemu.txt](evidence/analyzer-nopi-qemu.txt), [evidence/analyzer-pi-qemu.txt](evidence/analyzer-pi-qemu.txt).

## Not yet used or not yet captured

| Item | Status |
|---|---|
| Real hardware (Raspberry Pi 4 or x86 board), `make ARCH=aarch64` | NOT MEASURED |
