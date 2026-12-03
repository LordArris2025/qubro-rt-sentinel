# Kernel trace feasibility (Gate A): QNX 8.0 on QEMU

Date of capture: 2026-12-01. Platform: QNX 8.0.0 `x86pc` x86_64 guest under QEMU/KVM, 8 vCPUs, clock tick 1 ms. Numbers are QEMU numbers, not hardware numbers.

Status words: **VERIFIED** = observed and evidence is in this repository. **PENDING** = not done yet. **NOT MEASURED** = deliberately not claimed.

## Decision

**Gate A: PASSED (VERIFIED).** The stock Quick Start QEMU image can record a kernel event trace with `tracelogger`, and the host SDP `traceprinter` can decode it. The trace contains the scheduling and mutex events needed to show a priority inversion and its fix.

## How the traces were captured (VERIFIED)

On the guest, with `rt_sentinel_agent` v1.2 running in the background (the guest binary and the host build had the same md5):

```
/tmp/rt_sentinel_agent --stress-test        > /tmp/agent_nopi.log 2>&1 &
tracelogger -s 3 -f /tmp/inv_nopi.kev

/tmp/rt_sentinel_agent --stress-test --pi   > /tmp/agent_pi.log 2>&1 &
tracelogger -s 3 -f /tmp/inv_pi.kev
```

Files were copied to the host over HTTP and decoded with `traceprinter -f FILE`.

| Raw trace | Bytes | In this repository? |
|---|---|---|
| `inv_nopi.kev` | 1,429,635 | No. Kept locally. `scripts/sync.sh` refuses `*.kev` files by design. |
| `inv_pi.kev` | 1,600,607 | No. Kept locally. |

What is in the repository instead are decoded text excerpts, each with the trace header (`TRACE_ENCODING: 16 byte events`, `TRACE_CPU_NUM: 8`, `TRACE_SYS_RELEASE: 8.0.0`, `TRACE_CYCLES_PER_SEC: 3000282973`):

- [`trace-excerpt-nopi-qemu.txt`](trace-excerpt-nopi-qemu.txt): window around the first contended lock, no PI.
- [`trace-excerpt-pi-qemu.txt`](trace-excerpt-pi-qemu.txt): window around the first contended lock, with PI.

Both are filtered to the agent process and to `SYNC_MUTEX` events. The filter keeps a `SYNC_MUTEX_UNLOCK` on another mutex (`0x272560d620`) in the no-PI excerpt; it is not part of the agent's lock.

## Event types seen (VERIFIED)

- Thread state: `THRUNNING`, `THREADY`, `THINTR`, `THCONDVAR`, `THRECEIVE`, `THSEM`, `THNANOSLEEP`, `THMUTEX` (thread blocked on a mutex).
- Kernel calls: `KER_CALL` and `KER_EXIT` pairs, including `SYNC_MUTEX_LOCK/80` with the mutex address in `sync_p:`, and `SYNC_MUTEX_UNLOCK/81`.
- System: `SEND_IPI_64` / `IPI_64`, `INT_DELIVER`, timer events.

Limits of the format (VERIFIED from the decoded text):

- Thread-state lines carry only `pid` and `tid`. They carry no thread name and no priority, so a priority change itself is not visible.
- `KER_CALL` and `KER_EXIT` lines carry no `pid`/`tid`. In the two excerpts the caller can be matched from the nearby `THMUTEX` line, and the unlocker from the thread that was last `THRUNNING` on the same CPU.

## What the excerpts show

Thread roles come from `pidin` of an earlier run of the same binary, not from the trace: tid 2 = sampler (FIFO 50), tid 3 = low-priority lock holder (FIFO 10), tid 4 = hog (FIFO 30).

**No PI** (mutex `0x2b71456040`, pid 761885):

1. tid 2 calls `SYNC_MUTEX_LOCK` and becomes `THMUTEX`.
2. tid 4 (hog) runs for 18,050.6 us, in many `THREADY`/`THRUNNING` slices, then waits on `THSEM`.
3. tid 3 (holder) runs for 3,016.3 us, then calls `SYNC_MUTEX_UNLOCK` (on CPU 0, where tid 3 was running).
4. tid 2 becomes ready and `SYNC_MUTEX_LOCK` returns 1.6 us after the unlock.

Total time inside the lock call: 21,069.8 us. The holder, with priority 10, only ran after the middle-priority hog had finished.

**With PI** (mutex `0x3bb7af7040`, pid 843805):

1. tid 2 calls `SYNC_MUTEX_LOCK`. tid 3 (holder) becomes `THREADY` before tid 2 becomes `THMUTEX`.
2. tid 3 runs straight away, with no hog in between, for 3,006.5 us, then calls `SYNC_MUTEX_UNLOCK`.
3. `SYNC_MUTEX_LOCK` returns 2.9 us after the unlock. The hog runs only after the sampler goes to `THNANOSLEEP`.

Total time inside the lock call: 3,011.5 us. This is consistent with priority inheritance. The trace does not show the priority value; the boost is observed separately in the telemetry of the repeated runs (thread 3 reports priority 10 to 50 with PI and 10 to 10 without, see [../../bench/REPEATS.md](../../bench/REPEATS.md)).

Blocked time of `SYNC_MUTEX_LOCK` (`KER_EXIT` time minus `KER_CALL` time, converted with `TRACE_CYCLES_PER_SEC`), first four lock/exit pairs in each full trace:

| Trace | Pair 1 | Pair 2 | Pair 3 | Pair 4 |
|---|---|---|---|---|
| No PI | 21,069.8 us | 21,317.3 us | 21,242.2 us | 21,190.3 us |
| PI | 3,011.5 us | 3,027.9 us | 3,023.1 us | 3,023.8 us |

These agree with the agent's own measurements in [`bench/RESULTS.md`](../../bench/RESULTS.md) (lock hold about 22 to 24 ms without PI, 3.4 to 4.9 ms with PI).

## Caveats

- One capture per scenario, 3 seconds each. Only the first four lock/exit pairs of each were computed. **NOT MEASURED:** the distribution over all pairs.
- Holder attribution by "last thread running on the same CPU" was checked on one instance per scenario only.
- The tid-to-role mapping was taken from `pidin` of another run of the same binary and assumed identical.
- `THMUON_MUTEX` also appears in the traces (544 and 555 lines). Its meaning was not checked against documentation, so no claim uses it.
- QEMU timing is affected by host scheduling.
- Observed while testing: after `kill` (SIGTERM) the agent process stayed alive with its main thread in `REPLY` state and still held TCP port 9090; `kill -9` ended it. Cause found later (v2.0): the agent had no client and was waiting in `accept()`; see [sigterm-no-client-qemu.txt](sigterm-no-client-qemu.txt).

## PENDING

- DONE in v1.4 (see "Analyzer results" below): automatic analyzer: pair `KER_CALL`/`KER_EXIT`, attribute the caller from `THMUTEX`, find the holder from the matching `SYNC_MUTEX_UNLOCK`, name the thread that ran meanwhile, report the inversion duration.
- DONE in v1.6: repeated captures (3 per scenario) with mean and spread, see [../../bench/REPEATS.md](../../bench/REPEATS.md).

## Analyzer results (v1.4, VERIFIED on QEMU)

Tool: `host/analyzer/trace_analyzer.py`. Input: the full `traceprinter -f FILE.kev` text of the two captures above (81,847 and 90,926 lines). Commands:

```
traceprinter -f /tmp/inv_nopi.kev > /tmp/inv_nopi.txt
python3 host/analyzer/trace_analyzer.py /tmp/inv_nopi.txt --pid 761885 --prio 2=50 --prio 3=10 --prio 4=30
traceprinter -f /tmp/inv_pi.kev > /tmp/inv_pi.txt
python3 host/analyzer/trace_analyzer.py /tmp/inv_pi.txt --pid 843805 --prio 2=50 --prio 3=10 --prio 4=30
```

| Scenario | Contended locks (wait >= 100 us) | Verdicts | Mean wait | Max wait | Incomplete waits |
|---|---|---|---|---|---|
| No PI | 40 | 40 x `PRIORITY_INVERSION` | 21,191.0 us | 21,317.3 us | 1 |
| PI | 42 | 42 x `BOUNDED_BLOCKING` | 3,031.0 us | 3,072.0 us | 0 |

Full reports: [analyzer-nopi-qemu.txt](analyzer-nopi-qemu.txt), [analyzer-pi-qemu.txt](analyzer-pi-qemu.txt). The first waits agree with the hand-computed values above (for example 21,069.8 us and 3,011.5 us).

Caveats (the analyzer's claims are only as good as these):
- One 3 s capture per scenario. The scenario was not repeated.
- Priorities (tid 2 = 50, tid 3 = 10, tid 4 = 30) were supplied by hand from `pidin` of an earlier run. They are not in the trace. Without `--prio` the verdict is at most `INVERSION_CANDIDATE`.
- The holder is inferred: the thread running on the CPU at the first `SYNC_MUTEX_UNLOCK` of the same mutex after the waiter blocked.
- Thread run time is summed from `THRUNNING` slices. A `THREADY` of the running thread ends its slice, so the sums are slightly below the elapsed time (for example the holder shows 2.86 to 3.01 ms of run time for a 3 ms critical section).
- `THMUON_MUTEX` events are ignored because their meaning was not checked.
- Waits shorter than 100 us are not reported (`--min-us`). One no-PI wait had not finished when the capture ended and is counted as incomplete.
- QEMU numbers are not hardware numbers.

## Repeated captures (v1.6, VERIFIED on QEMU)

Three captures per traced scenario on 2026-12-03, each analyzed with the pid and the base priorities taken from the telemetry of the same run: no PI gave 40, 41 and 40 contended locks (all `PRIORITY_INVERSION`, mean waits 22,187.1 / 21,210.2 / 22,183.3 us); PI gave 43, 42 and 42 (all `BOUNDED_BLOCKING`, mean waits 3,030.5 / 3,026.2 / 3,026.0 us). The full tables, method and caveats are in [../../bench/REPEATS.md](../../bench/REPEATS.md). The raw traces of these runs were 2.6 to 2.8 MB, about twice the size of the first captures; the cause was not investigated.
