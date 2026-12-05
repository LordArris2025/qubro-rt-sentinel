# Devpost text (copy into the submission form)

Status words as everywhere in this repository: **VERIFIED** = observed and the evidence is stored here; **PENDING** = not done yet; **NOT MEASURED** = not claimed. All timing numbers are QEMU numbers, not hardware numbers.

## Form fields

| Field | Value |
|---|---|
| Project name | Qubro RT-Sentinel |
| Category | Developer Tooling & Host Tools |
| Bonus entries | Best Codelab / Tutorial; Best use of QNX-specific Technologies |
| Tagline (under 60 characters) | Find priority inversion on QNX from kernel traces |
| Code repository | https://github.com/LordArris2025/qubro-rt-sentinel (public before submission: PENDING) |
| Codelab / tutorial | CODELAB.md in the repository |
| Demo video | PENDING (link added after upload) |
| Built with | QNX SDP 8.0, qcc, C (agent, resource manager), Python 3 standard library (analyzer, explanation, report), QEMU/KVM, tracelogger / traceprinter |

## Short description

Real-time embedded systems in vehicles, robotics, industrial automation and medical devices depend on deterministic timing rather than average throughput. RT-Sentinel is a practical, QEMU-ready workflow for QNX 8.0 developers that connects low-level microkernel signals with fast host-side visualization and plain-language diagnostic guidance: a native agent streams microsecond telemetry to a host dashboard, and the kernel trace explains late responses. (This is background; nothing here was run on a vehicle, robot, industrial controller or medical device. All measurements are QEMU numbers.)

RT-Sentinel finds priority inversion on QNX 8.0. A small C agent measures how late a high-priority thread runs, a kernel trace shows who blocked whom, and a host-side analyzer names the thread that waited, the thread that held the lock, and the thread that ran in between. It then explains the result in plain language and shows that `PTHREAD_PRIO_INHERIT` removes the problem.

## Inspiration

In vehicles, robots, factory controllers and medical devices, a deadline missed once in a while can matter more than a good average. Jitter and priority inversion are the usual suspects, and on a real system the symptom is only "sometimes late". Priority inversion is easy to describe and hard to see. A high-priority thread waits for a mutex held by a low-priority thread, a middle-priority thread keeps the CPU, and the high-priority thread misses its deadline. On a real system the symptom is only "sometimes late". We wanted a tool that shows the cause from the kernel's own event trace instead of from guesswork.

## What it does

1. **Agent (C, on QNX).** Runs a 2 ms sampler at priority 50 and measures its response time with `ClockCycles()`. It streams JSON telemetry on TCP 9090. `--stress-test` creates the classic inversion on purpose (low thread holds a mutex, middle thread hogs the CPU, high thread waits); `--pi` creates the mutex with `PTHREAD_PRIO_INHERIT`.
2. **Kernel trace.** `tracelogger` records the kernel events on the guest; `traceprinter` decodes them on the host.
3. **Analyzer (Python).** Finds every contended `SYNC_MUTEX_LOCK`, finds the holder, adds up which threads ran while the waiter waited, and gives a verdict: `PRIORITY_INVERSION`, `BOUNDED_BLOCKING`, `INVERSION_CANDIDATE` or `UNKNOWN_HOLDER`.
4. **Live dashboard, explanation and report.** `sentinel_dashboard.py` serves a web page on the host with a real-time chart of response and jitter, a green/red status badge and the thread priorities (replay of recorded frames: VERIFIED; run against the live agent on QNX with priority inheritance ON, one session: VERIFIED; no long run). `explain_trace.py` writes a plain-language explanation from fixed rules (offline) and a one-file HTML report. Optionally a local model (Ollama) or the Meta Model API (Muse Spark 1.3) can rewrite the text; the rule-based text always stays as the authoritative part.
5. **Resource manager.** `sentinel_resmgr` registers `/dev/sentinel`; `cat /dev/sentinel` returns the latest telemetry frame.

## Where to look in the code

| What | File and function |
|---|---|
| Timing measurement (`ClockCycles()`), 2 ms sampler, priority 50 | `agent/src/rt_sentinel_agent.c`, `sampler_thread()` |
| Telemetry frame (JSON, every 50 ms, TCP 9090) | same file, `build_frame()` and the emitter loop in `main()` |
| Inversion on purpose: low holder, middle hog | same file, `low_thread()`, `hog_thread()` |
| The fix, `PTHREAD_PRIO_INHERIT` | same file, option `--pi` |
| Resource manager `/dev/sentinel` | `resmgr/src/sentinel_resmgr.c`, `io_read()`, `on_pulse()` |
| Trace parsing and verdicts | `host/analyzer/trace_analyzer.py`, `parse_trace()`, `analyze()` |
| Plain-language explanation | `host/explain/explain_trace.py`, `rule_based()` |
| Live host dashboard | `host/dashboard/sentinel_dashboard.py` |

## Results (VERIFIED, QNX 8.0 under QEMU/KVM)

Three runs per scenario, mean with min to max (`bench/REPEATS.md`):

| Scenario | Sampler response, max | Contended locks in a 3 s trace | Mean wait |
|---|---|---|---|
| Baseline | 12.3 us (8.6 to 19.4) | not traced | not traced |
| Priority inversion | 25,034.9 us (22,357.6 to 30,346.0) | 40 to 41, all `PRIORITY_INVERSION` | 21,860.2 us |
| Priority inheritance | 3,124.8 us (3,064.9 to 3,227.8) | 42 to 43, all `BOUNDED_BLOCKING` | 3,027.6 us |

A baseline kernel trace (agent without stress, one run, 3 s) was analysed on 2026-12-05: 0 contended locks, so the analyzer raised no false alarm in that run ([evidence](evidence/analyzer-baseline-qemu.txt)). One run only.

A 30-minute run of the agent without stress (QEMU, one run, 2026-12-05): the agent was still running at the end, all 36,000 telemetry frames arrived, 1,513 of 900,000 sampler periods were missed (0.17 %), the worst response was 505.9 us, and the worst jitter was 100.8 ms (at least one stall, cause not investigated). Memory use was not measured ([evidence](evidence/stability-30min-qemu.txt)).

With priority inheritance the telemetry shows the lock holder raised from priority 10 to 50 in all three runs.

## How we built it

Host: Manjaro Linux with QNX SDP 8.0; the agent and the resource manager are built with `qcc` (`gcc_ntox86_64`). Guest: the QNX 8.0 Quick Start image under QEMU/KVM. The analyzer and the explanation layer are Python standard library only, with 21 unit tests. A clean clone of the repository was built and produced the same agent binary (md5) that was measured on the guest.

## QNX-specific technologies used

`ClockCycles()`, POSIX threads with fixed priorities (`SCHED_FIFO`), `PTHREAD_PRIO_INHERIT`, `tracelogger` and `traceprinter` kernel event tracing (mutex events), `pidin`, and a resource manager built with `dispatch_create()`, `resmgr_attach()`, `iofunc_*`, `pulse_attach()` and `MsgSendPulse()`. Evidence per item: `docs/QNX_EVIDENCE.md`.

## Challenges

- Per-CPU trace buffers are not in time order, so events are sorted by timestamp before analysis.
- The analyzer needs thread priorities, which a trace does not contain; they are supplied from telemetry or `--prio`.
- One run reached 30,346.0 us and is not explained by its trace; it is reported, not removed.
- An agent with no client connected ignores SIGTERM because its main thread waits in `accept()`; found by test, documented, not fixed so that the measured binary stays unchanged.

## What we learned

The trace shows the mechanism, not just the symptom: in every inversion run a third thread ran for most of the wait, and with inheritance the same lock was held for about one critical section. Small local language models (4B parameters) can restate such a result but can also reverse its meaning, so the rule-based text stays authoritative.

## Related work

QNX documents a manual way to find priority inversion with the IDE System Profiler: find the slow time window, zoom the timeline, read the thread states (for example Semaphore Blocked) and step through the event log ([Detecting priority inversion, QNX SDP 8.0](https://qnx.com/developers/docs/8.0/com.qnx.doc.ide.userguide/topic/detecting_priority_inversion.html)). RT-Sentinel automates that reading for mutexes: it takes the kernel trace and reports, for every blocked lock, the waiter, the holder, the threads that ran in between and a verdict, with live telemetry and a dashboard, and it checks the fix with `PTHREAD_PRIO_INHERIT`. It does not replace the System Profiler. We do not claim that no other tool or project does something similar; this was checked on the web on 2026-12-05 and only partly (QNX documentation and a few hackathon pages).

## What is next

Run on real hardware (all numbers here are QEMU numbers); load-test and harden the resource manager; dashboard history and several agents at once; try a larger model for the explanation.

## Honest limits

- QEMU numbers only; NOT MEASURED on real hardware.
- The remote-model option (`--remote`, Meta Model API, Muse Spark 1.3) was called live once on one input and returned a correct rewrite (`docs/evidence/explain-remote-muse-spark.txt`); repeatability and other inputs are NOT MEASURED. The local-model option was run with two Nemotron 4B models; their answers are in `docs/evidence/explain-local-llm.txt` and one of them reversed the direction of priority inheritance.
- The resource manager is a demo: one frame per `open()`, needs root, no authentication.
- Full list: `docs/KNOWN_LIMITATIONS.md`.

## AI assistance

Claude (Anthropic) was used as a coding and documentation assistant. The author ran all builds, QEMU sessions, measurements and traces, and the numbers come from those runs. By default no AI model is called by the project; the optional `--local` and `--remote` flags are described in `PRIVACY.md`.
