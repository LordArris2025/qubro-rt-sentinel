# Qubro RT-Sentinel: one page for judges and reviewers

Why this matters: Real-time embedded systems used in vehicles, robotics, industrial automation and medical devices depend on deterministic timing, not on average throughput alone: a task that is usually fast but sometimes very late is a defect. This is general background for why timing tools matter. RT-Sentinel has not been run on any vehicle, robot, industrial controller or medical device; everything measured here comes from a QNX 8.0 guest under QEMU. RT-Sentinel gives a QNX developer a practical, QEMU-ready workflow: microsecond telemetry from a small native agent, a live host dashboard, the kernel trace that shows who blocked whom, and a plain-language explanation of the result.

Status words: **VERIFIED** = observed on a QNX 8.0 guest (or checked in this repository) and the evidence is stored here. **PENDING** = not done yet. **NOT MEASURED** = deliberately not claimed. All timing numbers are QEMU numbers, not hardware numbers.

| | |
|---|---|
| Hackathon | QNX 8.0 Global Hackathon (Devpost) |
| Category | Developer Tooling & Host Tools |
| Bonus entries | Best Codelab / Tutorial ([CODELAB.md](CODELAB.md)); Best use of QNX-specific Technologies ([docs/QNX_EVIDENCE.md](docs/QNX_EVIDENCE.md)) |
| Platform | QNX SDP 8.0, target OS 8.0.0 `x86pc`, QEMU x86_64 guest, `qcc` variant `gcc_ntox86_64` |
| Version | v2.6.13, see [CHANGELOG.md](CHANGELOG.md) |
| Demo video | https://youtu.be/4eYLut5tXlY (2:50) |

## 30-second summary

RT-Sentinel is a developer tool for finding priority inversion on QNX 8.0. A native C agent measures scheduling jitter and response time with `ClockCycles()` and streams JSON frames to a Python host tool. A stress mode reproduces priority inversion on purpose, and `--pi` fixes it with `PTHREAD_PRIO_INHERIT`. A host analyzer then reads the QNX kernel trace (`tracelogger` + `traceprinter`), finds each blocked mutex lock, names the lock holder and the thread that ran meanwhile, and gives a verdict. A small QNX resource manager publishes the latest frame at `/dev/sentinel`. No AI is used in the tool today (see the criteria table).

## What was measured (VERIFIED, QEMU)

Three runs per scenario (2026-12-03, agent v1.2, mean of the runs with min to max):

| Scenario | Agent: sampler response, max | Kernel trace + analyzer: contended locks per 3 s, mean wait |
|---|---|---|
| Baseline | 12.3 us (8.6 to 19.4) | not traced |
| Priority inversion (`--stress-test`) | 25,034.9 us (22,357.6 to 30,346.0) | 40 to 41, all `PRIORITY_INVERSION`; 21,860.2 us |
| Priority inheritance (`--stress-test --pi`) | 3,124.8 us (3,064.9 to 3,227.8) | 42 to 43, all `BOUNDED_BLOCKING`; 3,027.6 us |

A baseline kernel trace (agent without stress, one run, 3 s) was analysed on 2026-12-05: 0 contended locks, so the analyzer raised no false alarm in that run ([evidence](docs/evidence/analyzer-baseline-qemu.txt)). One run only.

A 30-minute run of the agent without stress (QEMU, one run, 2026-12-05): the agent was still running at the end, all 36,000 telemetry frames arrived, 1,513 of 900,000 sampler periods were missed (0.17 %), the worst response was 505.9 us, and the worst jitter was 100.8 ms (at least one stall, cause not investigated). Memory use was not measured ([evidence](docs/evidence/stability-30min-qemu.txt)).

With priority inheritance the telemetry shows the lock holder (thread 3) raised from priority 10 to 50 in all three runs; without it the holder stays at 10.

First measurements (2026-12-01, one run each, different method): baseline 39.7 us; inversion about 21 ms typical and 27.0 ms worst; PI 3.1 to 3.56 ms. First trace: 40 locks with a mean wait of 21,191.0 us (max 21,317.3 us) without PI, 42 locks with a mean of 3,031.0 us (max 3,072.0 us) with PI.

Sources: [bench/RESULTS.md](bench/RESULTS.md), [docs/evidence/TRACE_NOTES.md](docs/evidence/TRACE_NOTES.md), [docs/evidence/analyzer-nopi-qemu.txt](docs/evidence/analyzer-nopi-qemu.txt), [docs/evidence/analyzer-pi-qemu.txt](docs/evidence/analyzer-pi-qemu.txt). Method and raw data of the repeated runs: [bench/REPEATS.md](bench/REPEATS.md). Limits: [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md).

## Submission requirements and where the evidence is

| Requirement | Evidence | Status |
|---|---|---|
| Runs on QNX 8.0 | Agent built with `qcc` ([agent/Makefile](agent/Makefile)) and run on a QNX 8.0 QEMU guest: [bench/RESULTS.md](bench/RESULTS.md), [docs/evidence/priority-inversion-diag-qemu.txt](docs/evidence/priority-inversion-diag-qemu.txt), [docs/evidence/host-build.txt](docs/evidence/host-build.txt) | VERIFIED (QEMU) |
| Public repository with an open-source license detectable in About | GNU AGPL-3.0 [LICENSE](LICENSE) is in the repository | VERIFIED (shown in the About section; public status stated by the author) |
| Build and run instructions: QNX version, target, toolchain | [README.md](README.md) "Build and run", [CODELAB.md](CODELAB.md) | VERIFIED (steps were run by the author); host build, tests and doc checks re-run from a clean clone VERIFIED ([evidence](docs/evidence/clean-clone-build.txt)); guest steps not re-run from the clone |
| Text description of features | [README.md](README.md) | VERIFIED; Devpost text drafted in [docs/DEVPOST.md](docs/DEVPOST.md), form submission PENDING |
| QNX use identified by file and function | [docs/QNX_EVIDENCE.md](docs/QNX_EVIDENCE.md) | VERIFIED |
| Demo video, public on YouTube, under 3 minutes, footage on the target | https://youtu.be/4eYLut5tXlY | VERIFIED (2:50; public visibility stated by the author) |
| Category selected | Developer Tooling & Host Tools | PENDING (Devpost form) |
| Codelab URL in the designated field | [CODELAB.md](CODELAB.md) | PENDING (needs the public repository URL) |
| New or significantly updated during the submission period | `git log --reverse` (first commit 4f4963e, 2026-12-01) | VERIFIED |
| No secrets, keys or license serials in the repository | `.gitignore`; `scripts/sync.sh` refuses key files and secret patterns; `scripts/doc_check.py` scans tracked files | VERIFIED by design; re-run before submitting |
| No third-party trademarks or copyrighted music in the video | video | PENDING |
| English materials | all documents in this repository are in English | VERIFIED |

## Judging criteria and where to look

| Criterion | Where to look | Status |
|---|---|---|
| Technological Implementation | [agent/src/rt_sentinel_agent.c](agent/src/rt_sentinel_agent.c), [resmgr/src/sentinel_resmgr.c](resmgr/src/sentinel_resmgr.c), [host/analyzer/trace_analyzer.py](host/analyzer/trace_analyzer.py), [docs/QNX_EVIDENCE.md](docs/QNX_EVIDENCE.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Agent, collector, analyzer and resource manager VERIFIED (QEMU) |
| Design | [README.md](README.md), [CODELAB.md](CODELAB.md); the analyzer prints a plain-text report and JSON | VERIFIED (text tools, static HTML report); live dashboard: 9 unit tests and a browser run on the recorded frames VERIFIED ([screenshot](docs/evidence/dashboard-replay-v13_nopi.png)), run against the live agent with priority inheritance ON VERIFIED ([live PI status](docs/evidence/dashboard-live-pi-status.png), [live PI analysis](docs/evidence/dashboard-live-pi-analysis.png)) |
| Potential Impact | A repeatable way to show, with kernel-trace numbers, whether a mutex needs priority inheritance: [CODELAB.md](CODELAB.md) | VERIFIED on QEMU; real hardware NOT MEASURED |
| Innovation and AI Creativity | The analyzer turns raw kernel events into a holder / hog / verdict report using fixed rules; `host/explain/explain_trace.py` turns that report into plain-language text and a one-file HTML report (VERIFIED on fixtures). An optional `--remote` mode sends a numbers-only summary to the Meta Model API (Muse Spark 1.3); one live call (2026-12-06, one input) returned a correct rewrite (`docs/evidence/explain-remote-muse-spark.txt`); request and parsing are also unit-tested with a fake connection. `--local` uses a model on the same computer (Nemotron 4B models run by the author; evidence in `docs/evidence/explain-local-llm.txt`); small models can misstate facts, so their text is shown after the rule-based text with a warning | VERIFIED (rule-based part; local model runs); VERIFIED (remote model call, one run) |

## Related work

QNX documents a manual way to find priority inversion with the IDE System Profiler: find the slow time window, zoom the timeline, read the thread states (for example Semaphore Blocked) and step through the event log ([Detecting priority inversion, QNX SDP 8.0](https://qnx.com/developers/docs/8.0/com.qnx.doc.ide.userguide/topic/detecting_priority_inversion.html)). RT-Sentinel automates that reading for mutexes: it takes the kernel trace and reports, for every blocked lock, the waiter, the holder, the threads that ran in between and a verdict, with live telemetry and a dashboard, and it checks the fix with `PTHREAD_PRIO_INHERIT`. It does not replace the System Profiler. We do not claim that no other tool or project does something similar; this was checked on the web on 2026-12-05 and only partly (QNX documentation and a few hackathon pages).

## Try it in 2 minutes without QNX

You do not need QNX, QEMU or a license for this. It needs only Python 3.9+ on Linux or macOS and runs the host-side tools on kernel-trace excerpts that were recorded on QNX 8.0 under QEMU (the QNX parts, the agent and the resource manager, are shown in the video and in the code).

```bash
git clone https://github.com/LordArris2025/qubro-rt-sentinel && cd qubro-rt-sentinel
python3 -m unittest discover -s tests          # 30 tests, ends with OK
python3 host/analyzer/trace_analyzer.py tests/fixtures/excerpt_nopi.txt --pid 761885 --prio 2=50 --prio 3=10 --prio 4=30 --json /tmp/nopi.json
python3 host/explain/explain_trace.py /tmp/nopi.json
python3 host/analyzer/trace_analyzer.py tests/fixtures/excerpt_pi.txt --pid 843805 --prio 2=50 --prio 3=10 --prio 4=30
```

Expected: the first analyzer run ends with `PRIORITY_INVERSION 1` (the middle-priority thread, tid 4, ran 85% of the window while the holder, tid 3, could not run); the explanation prints the same in plain words and names priority inheritance as the fix; the last run (the same program with priority inheritance) ends with `BOUNDED_BLOCKING 1`. These are two short excerpts, not the full 3 s traces; the full numbers are in `bench/REPEATS.md`.

To see the dashboard on recorded frames: `python3 host/dashboard/sentinel_dashboard.py --replay bench/runs/v13_nopi.jsonl --loop`, then open http://127.0.0.1:8080 (stop it with Ctrl+C).

## How to reproduce

Follow [CODELAB.md](CODELAB.md) (step by step) or "Build and run" in [README.md](README.md). Unit tests of the analyzer need only Python: `python3 -m unittest discover -s tests`.

## AI assistance

This project was developed with AI coding and documentation assistance. Builds, measurements and traces were run by the author on QNX. See [THIRD_PARTY.md](THIRD_PARTY.md).
