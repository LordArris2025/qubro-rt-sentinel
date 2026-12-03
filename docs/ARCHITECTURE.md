# Architecture

Status words: **VERIFIED** = observed on a QNX 8.0 QEMU guest, evidence in this repository. **PENDING** = not done yet. **NOT MEASURED** = not claimed.

## Overview

```mermaid
flowchart LR
  subgraph G["QNX 8.0 guest (QEMU)"]
    S["sampler thread<br/>SCHED_FIFO 50"] --> W[("window of timing samples")]
    E["emitter (main thread)<br/>SCHED_FIFO 40"] --> W
    L["stress: low thread<br/>FIFO 10, holds mutex"] -.-> M{{"mutex g_res"}}
    H["stress: hog thread<br/>FIFO 30, burns CPU"] -.->|preempts| L
    S -.->|needs| M
    TL["tracelogger"] --> K[("trace file .kev")]
  end
  E -- "JSON lines, TCP 9090" --> C["sentinel_host.py<br/>live view + JSONL log"]
  K -- "copied over HTTP" --> TP["traceprinter (SDP, host)"]
  TP --> A["trace_analyzer.py"]
  A --> R["text report + JSON"]
```

Two independent views of the same event:

1. **Agent telemetry** (VERIFIED): the sampler measures its own jitter and response time with `ClockCycles()`. This shows *that* the response time grew.
2. **Kernel trace analysis** (VERIFIED): `tracelogger` records kernel events, `traceprinter` decodes them, and the analyzer shows *why*: which thread held the lock and which thread ran while the sampler was blocked.

## Components

| Component | File | Language | Role |
|---|---|---|---|
| Target agent | [agent/src/rt_sentinel_agent.c](../agent/src/rt_sentinel_agent.c) | C (QNX, `qcc`) | Sampler, emitter, stress scenario, telemetry server |
| Tick probe | [agent/tools/tickprobe.c](../agent/tools/tickprobe.c) | C | Measures the guest clock tick and timer behaviour |
| Host collector | [host/sentinel_host.py](../host/sentinel_host.py) | Python 3.9+ | Reads frames, prints alerts, writes JSONL |
| Trace analyzer | [host/analyzer/trace_analyzer.py](../host/analyzer/trace_analyzer.py) | Python 3.9+ | Finds contended mutex locks in `traceprinter` text |
| Resource manager | [resmgr/src/sentinel_resmgr.c](../resmgr/src/sentinel_resmgr.c) | C (QNX, `qcc`) | Registers `/dev/sentinel`; serves the latest agent frame to any process that reads it |
| Tests | [tests/test_trace_analyzer.py](../tests/test_trace_analyzer.py) | Python `unittest` | Analyzer acceptance tests on trace excerpts |
| Helpers | [scripts/](../scripts) | bash, Python | Environment check, commit guard, documentation check, repeated-run capture on the guest (`guest_capture.sh`) and its analysis on the host (`analyze_repeats.py`) |

## Agent threads

| tid | Role | Policy / priority | Notes |
|---|---|---|---|
| 1 | Emitter (main thread) | FIFO 40 | Builds and sends one frame every 50 ms |
| 2 | Sampler | FIFO 50 | Wakes every `--period-us` (default 2000), measures jitter and response; in stress mode locks the contended mutex every period |
| 3 | Low-priority holder (stress only) | FIFO 10 | Takes the mutex and needs 3 ms of CPU inside it |
| 4 | Hog (stress only) | FIFO 30 | Burns 20 ms of CPU, released by a semaphore only after the holder has the lock |

The tid-to-priority mapping is visible in the `threads` field of the telemetry frames (for example in `bench/runs/v13_nopi.jsonl`). In stress mode the low thread, hog and sampler are pinned to CPU 0 (`ThreadCtl(_NTO_TCTL_RUNMASK)`) so that the inversion repeats.

## The priority-inversion scenario

1. The low thread (FIFO 10) locks `g_res` and posts a semaphore.
2. The hog (FIFO 30) is released and starts burning CPU. It preempts the low thread.
3. The sampler (FIFO 50) wakes and needs `g_res`. Without priority inheritance it blocks until the low thread, which cannot run while the hog runs, finishes its 3 ms of work. Observed: about 21 ms.
4. With `--pi` the mutex uses `PTHREAD_PRIO_INHERIT`: the holder inherits priority 50, finishes its 3 ms critical section first, and the hog runs only afterwards. Observed: about 3 ms. The trace carries no priority values; the boost is observed in the telemetry instead: with PI the holder (tid 3) reports priority 10 to 50 over a run, without PI it stays at 10 ([../bench/REPEATS.md](../bench/REPEATS.md)).

Measured results are in [../bench/RESULTS.md](../bench/RESULTS.md) and [evidence/TRACE_NOTES.md](evidence/TRACE_NOTES.md).

## Trace analyzer algorithm

Input: text from `traceprinter -f FILE.kev`. Time is converted from clock cycles with `TRACE_CYCLES_PER_SEC` from the header.

1. Parse event lines (`THREAD`, `KER_CALL`, `KER_EXIT`) and sort them by timestamp. The raw file holds one buffer per CPU, so timestamps are not monotonic across the file.
2. Track which thread runs on each CPU from `THRUNNING`; build run segments.
3. A `KER_CALL SYNC_MUTEX_LOCK` followed on the same CPU by `THMUTEX` is a **contended lock**; that thread is the waiter. The call ends at the next `KER_EXIT SYNC_MUTEX_LOCK` on the CPU where the waiter runs again.
4. The **holder** is the thread running on its CPU at the first `SYNC_MUTEX_UNLOCK` with the same mutex address after the waiter blocked (an inference; `KER_CALL` lines carry no thread id).
5. Sum the run time of every thread inside the blocked window.
6. Verdict: `PRIORITY_INVERSION` when a third thread of the same process, with a priority strictly between holder and waiter, ran at least 10 % of the window; `INVERSION_CANDIDATE` when such a thread ran but priorities were not supplied; `BOUNDED_BLOCKING` when no third thread ran significantly; `UNKNOWN_HOLDER` when no unlock was found.

Priorities are not in the trace. They are used only when supplied with `--prio TID=PRIORITY` (taken from the telemetry `threads` field or from `pidin`). `THMUON_MUTEX` events are ignored because their meaning was not checked.

## Resource manager `/dev/sentinel`

```mermaid
flowchart LR
  AG["rt_sentinel_agent"] -- "JSON lines, TCP 9090" --> RD["reader thread"]
  RD -- "newest frame" --> ST[("staging buffer + mutex")]
  RD -- "MsgSendPulse" --> DT["dispatch thread"]
  ST -- "copied on pulse" --> DT
  DT -- "read() reply" --> CL["any process: cat /dev/sentinel"]
```

- A reader thread connects to the agent on 127.0.0.1:9090 (and reconnects), keeps the newest line in a staging buffer and sends a pulse to the resource manager's own channel.
- The pulse handler runs in the dispatch thread and copies the staging buffer to the published buffer. Only the dispatch thread reads the published buffer, so `io_read()` needs no lock.
- Each `open()` gets one frame; a second `read()` returns 0 bytes. When the agent disconnects the frame is withdrawn and a read returns an error line instead of stale data.
- It is the agent's only TCP client while it runs, so the host collector cannot connect at the same time. The agent is not changed.
- Evidence: [evidence/resmgr-qemu.txt](evidence/resmgr-qemu.txt).

## Design decisions

- **Period of 2 ms by default.** The guest clock tick is 1 ms ([evidence/tickprobe-qemu.txt](evidence/tickprobe-qemu.txt)), so shorter periods are quantised to the tick.
- **Deterministic hog release.** A semaphore releases the hog only after the low thread holds the lock, so the inversion does not depend on timing luck.
- **Files over HTTP.** SSH with default credentials was refused on the Quick Start image, so the binary and traces move over HTTP on a static-IP host-to-guest link.
- **Standard library only on the host.** Nothing to install besides Python.
- **Raw traces stay out of the repository.** `scripts/sync.sh` refuses `.kev` files; filtered text excerpts and analyzer reports are committed instead.

## Planned, not implemented

- Dashboard and an evidence-grounded explanation layer (PENDING).
