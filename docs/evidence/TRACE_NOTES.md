# Kernel trace feasibility (Gate A): QNX 8.0 on QEMU

Date of capture: 2026-12-01. Platform: QNX 8.0.0 `x86pc` x86_64 guest under QEMU/KVM, 8 vCPUs, clock tick 1 ms. Numbers are QEMU numbers, not hardware numbers.

Status words: **VERIFIED** = observed and evidence is in this repository. **PENDING** = not done yet. **NOT MEASURED** = deliberately not claimed.

## Decision

**Gate A: PASSED (VERIFIED).** The stock Quick Start QEMU image can record a kernel event trace with `tracelogger`, and the host SDP `traceprinter` can decode it. The trace contains the scheduling and mutex events needed to show a priority inversion and its fix.

## How the traces were captured (VERIFIED)

On the guest, with `rt_sentinel_agent` v1.2 running in the background (binary md5 on guest and host build were identical):

```
/tmp/rt_sentinel_agent --stress-test        > /tmp/agent_nopi.log 2>&1 &
tracelogger -s 3 -f /tmp/inv_nopi.kev

/tmp/rt_sentinel_agent --stress-test --pi   > /tmp/agent_pi.log 2>&1 &
tracelogger -s 3 -f /tmp/inv_pi.kev
```

Files were copied to the host over HTTP and decoded with `traceprinter -f FILE`.

| File | Bytes |
|---|---|
| `trace-inversion-nopi-qemu.kev` | 1,429,635 |
| `trace-inversion-pi-qemu.kev` | 1,600,607 |

Header of the decoded trace: `TRACE_ENCODING: 16 byte events`, `TRACE_CPU_NUM: 8`, `TRACE_SYS_RELEASE: 8.0.0`, `TRACE_CYCLES_PER_SEC: 3000282973`.

## Event types seen (VERIFIED)

- Thread state: `THRUNNING`, `THREADY`, `THINTR`, `THCONDVAR`, `THRECEIVE`, `THMUTEX` (thread blocked on a mutex).
- Kernel calls: `KER_CALL` and `KER_EXIT` pairs, including `SYNC_MUTEX_LOCK/80` with the mutex address in `sync_p:`, and `SYNC_MUTEX_UNLOCK`.
- System: `SEND_IPI_64` / `IPI_64`, `INT_DELIVER`, timer events.

Limits of the format (VERIFIED from the decoded text):

- Thread-state lines carry only `pid` and `tid`. They carry no thread name and no priority.
- `KER_CALL` and `KER_EXIT` lines carry no `pid`/`tid`. The calling thread has to be matched from the nearby `THMUTEX` / `THRUNNING` lines.

## What the trace shows

Thread roles in the agent process come from `pidin` of an earlier run of the same binary, not from the trace: tid 2 = sampler (FIFO 50), tid 3 = low-priority lock holder (FIFO 10), tid 4 = hog (FIFO 30).

Without priority inheritance (`--stress-test`), mutex `0x2b71456040`:

```
KER_CALL  :SYNC_MUTEX_LOCK/80 sync_p:0x0000002b71456040
THREAD    :THMUTEX     pid:761885 tid:2      <- sampler blocks on the mutex
THREAD    :THRUNNING   pid:761885 tid:4      <- hog runs, not the lock holder
```

With priority inheritance (`--stress-test --pi`), mutex `0x3bb7af7040`:

```
KER_CALL  :SYNC_MUTEX_LOCK/80 sync_p:0x0000003bb7af7040
THREAD    :THREADY     pid:843805 tid:3      <- lock holder made ready
THREAD    :THMUTEX     pid:843805 tid:2      <- sampler blocks on the mutex
THREAD    :THRUNNING   pid:843805 tid:3      <- lock holder runs, not the hog
```

Blocked time of the `SYNC_MUTEX_LOCK` call, `KER_EXIT` time minus `KER_CALL` time, converted with `TRACE_CYCLES_PER_SEC`. These are the first four lock/exit pairs in each file:

| Trace | Pair 1 | Pair 2 | Pair 3 | Pair 4 |
|---|---|---|---|---|
| No PI | 21,069.8 us | 21,317.3 us | 21,242.2 us | 21,190.3 us |
| PI | 3,011.5 us | 3,027.9 us | 3,023.1 us | 3,023.8 us |

These agree with the agent's own measurements in [`bench/RESULTS.md`](../../bench/RESULTS.md) (lock hold about 22 to 24 ms without PI, 3.4 to 4.9 ms with PI).

## Caveats

- One capture per scenario, 3 seconds each. Only the first four lock/exit pairs of each were checked by hand. **NOT MEASURED:** the distribution over all pairs.
- The tid-to-role mapping was taken from `pidin` of another run of the same binary and assumed identical.
- `THMUON_MUTEX` also appears in the traces (544 and 555 lines). Its meaning was not checked against documentation, so it is not used for any claim.
- The count 84 of `SYNC_MUTEX_LOCK` in the PI trace counts both `KER_CALL` and `KER_EXIT` lines.
- QEMU timing is affected by host scheduling.

## PENDING

- Automatic analyzer: pair `KER_CALL`/`KER_EXIT`, attribute the caller from `THMUTEX`, find the holder from the matching `SYNC_MUTEX_UNLOCK`, name the thread that ran meanwhile, report the inversion duration.
- Repeat captures (at least 3 per scenario) with mean and spread.
