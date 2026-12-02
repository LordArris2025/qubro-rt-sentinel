# Qubro RT-Sentinel: one page for judges and reviewers

Status words: **VERIFIED** = observed on a QNX 8.0 guest (or checked in this repository) and the evidence is stored here. **PENDING** = not done yet. **NOT MEASURED** = deliberately not claimed. All timing numbers are QEMU numbers, not hardware numbers.

| | |
|---|---|
| Hackathon | QNX 8.0 Global Hackathon (Devpost) |
| Category | Developer Tooling & Host Tools |
| Bonus entries | Best Codelab / Tutorial ([CODELAB.md](CODELAB.md)); Best use of QNX-specific Technologies ([docs/QNX_EVIDENCE.md](docs/QNX_EVIDENCE.md)) |
| Platform | QNX SDP 8.0, target OS 8.0.0 `x86pc`, QEMU x86_64 guest, `qcc` variant `gcc_ntox86_64` |
| Version | v1.5, see [CHANGELOG.md](CHANGELOG.md) |
| Demo video | PENDING |

## 30-second summary

RT-Sentinel is a developer tool for finding priority inversion on QNX 8.0. A native C agent measures scheduling jitter and response time with `ClockCycles()` and streams JSON frames to a Python host tool. A stress mode reproduces priority inversion on purpose, and `--pi` fixes it with `PTHREAD_PRIO_INHERIT`. A host analyzer then reads the QNX kernel trace (`tracelogger` + `traceprinter`), finds each blocked mutex lock, names the lock holder and the thread that ran meanwhile, and gives a verdict. No AI is used in the tool today (see the criteria table).

## What was measured (VERIFIED, QEMU, one capture per scenario)

| Scenario | Agent: sampler response, max | Kernel trace + analyzer: blocked lock, mean / max |
|---|---|---|
| Baseline | 39.7 us | not traced |
| Priority inversion (`--stress-test`) | 27.0 ms worst | 40 locks, all `PRIORITY_INVERSION`; 21,191.0 us / 21,317.3 us |
| Priority inheritance (`--stress-test --pi`) | 3.1 to 3.56 ms | 42 locks, all `BOUNDED_BLOCKING`; 3,031.0 us / 3,072.0 us |

Sources: [bench/RESULTS.md](bench/RESULTS.md), [docs/evidence/TRACE_NOTES.md](docs/evidence/TRACE_NOTES.md), [docs/evidence/analyzer-nopi-qemu.txt](docs/evidence/analyzer-nopi-qemu.txt), [docs/evidence/analyzer-pi-qemu.txt](docs/evidence/analyzer-pi-qemu.txt). Not yet repeated; see [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md).

## Submission requirements and where the evidence is

| Requirement | Evidence | Status |
|---|---|---|
| Runs on QNX 8.0 | Agent built with `qcc` ([agent/Makefile](agent/Makefile)) and run on a QNX 8.0 QEMU guest: [bench/RESULTS.md](bench/RESULTS.md), [docs/evidence/priority-inversion-diag-qemu.txt](docs/evidence/priority-inversion-diag-qemu.txt), [docs/evidence/host-build.txt](docs/evidence/host-build.txt) | VERIFIED (QEMU) |
| Public repository with an open-source license detectable in About | MIT [LICENSE](LICENSE) is in the repository | PENDING (repository is made public just before submission) |
| Build and run instructions: QNX version, target, toolchain | [README.md](README.md) "Build and run", [CODELAB.md](CODELAB.md) | VERIFIED (steps were run by the author); re-run from a clean clone PENDING |
| Text description of features | [README.md](README.md) | VERIFIED; Devpost text PENDING |
| QNX use identified by file and function | [docs/QNX_EVIDENCE.md](docs/QNX_EVIDENCE.md) | VERIFIED |
| Demo video, public on YouTube, under 3 minutes, footage on the target | link will be added to the README | PENDING |
| Category selected | Developer Tooling & Host Tools | PENDING (Devpost form) |
| Codelab URL in the designated field | [CODELAB.md](CODELAB.md) | PENDING (needs the public repository URL) |
| New or significantly updated during the submission period | `git log --reverse` (first commit 4f4963e, 2026-12-01) | VERIFIED |
| No secrets, keys or license serials in the repository | `.gitignore`; `scripts/sync.sh` refuses key files and secret patterns; `scripts/doc_check.py` scans tracked files | VERIFIED by design; re-run before submitting |
| No third-party trademarks or copyrighted music in the video | video | PENDING |
| English materials | all documents in this repository are in English | VERIFIED |

## Judging criteria and where to look

| Criterion | Where to look | Status |
|---|---|---|
| Technological Implementation | [agent/src/rt_sentinel_agent.c](agent/src/rt_sentinel_agent.c), [host/analyzer/trace_analyzer.py](host/analyzer/trace_analyzer.py), [docs/QNX_EVIDENCE.md](docs/QNX_EVIDENCE.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Agent, collector and analyzer VERIFIED (QEMU); resource manager PENDING |
| Design | [README.md](README.md), [CODELAB.md](CODELAB.md); the analyzer prints a plain-text report and JSON | VERIFIED (text tools); dashboard PENDING |
| Potential Impact | A repeatable way to show, with kernel-trace numbers, whether a mutex needs priority inheritance: [CODELAB.md](CODELAB.md) | VERIFIED on QEMU; real hardware NOT MEASURED |
| Innovation and AI Creativity | The analyzer turns raw kernel events into a holder / hog / verdict report using fixed rules. No AI model is used. An AI explanation layer is planned, not implemented | PENDING |

## How to reproduce

Follow [CODELAB.md](CODELAB.md) (step by step) or "Build and run" in [README.md](README.md). Unit tests of the analyzer need only Python: `python3 -m unittest discover -s tests`.

## AI assistance

This project was developed with Claude (Anthropic) as a coding and documentation assistant. Builds, measurements and traces were run by the author on QNX. See [THIRD_PARTY.md](THIRD_PARTY.md).
