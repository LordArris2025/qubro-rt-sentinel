# Changelog

## v2.6.13 (2026-12-07)
- Demo video re-uploaded (same footage and narration, two slides corrected to match the code: the optional remote model is the Meta Model API). New link in README, JUDGES and DEVPOST. Documentation only.

## v2.6.12 (2026-12-07)
- License changed from MIT to GNU AGPL-3.0 by the copyright holder (single author). `LICENSE` is the official AGPL-3.0 text; README, JUDGES and THIRD_PARTY updated. Earlier tags and commits were published under MIT; the change applies from this version. No code changed.

## v2.6.11 (2026-12-07)
- Demo video link (YouTube, 2:50) and public repository status recorded in README, JUDGES, DEVPOST and KNOWN_LIMITATIONS. Test count in DEVPOST corrected to 30. Documentation only.

## v2.6.10 (2026-12-06)
- Documentation only: a section "Try it in 2 minutes without QNX" in README and JUDGES (unit tests, analyzer on two recorded excerpts, plain-language explanation). The commands were run before the text was written.

## v2.6.9 (2026-12-06)
- Documentation wording only: the AI-assistance statement in README, JUDGES, DEVPOST and THIRD_PARTY no longer names a product; one closing line of `agent/tools/tickprobe.c` reworded. No measured binary or number changed (the agent is untouched).

## v2.6.8 (2026-12-06)
- The optional remote explanation now targets the Meta Model API (Muse Spark 1.3, OpenAI-style chat completions at `api.meta.ai`) instead of the earlier remote option. Flag `--ai` is now `--remote`; key variable `META_API_KEY`; `--remote-url` must be https. Tests updated (fake connection). The request uses `reasoning_effort` low and 4000 tokens because the model reasons first (a 1500-token limit gave an empty answer); an empty answer is reported with its finish reason. Evidence: one live run on 2026-12-06 (`docs/evidence/explain-remote-muse-spark.txt`), one input. The rule-based text stays the authoritative part.

## v2.6.7 (2026-12-05)
- Evidence: 30-minute run of the baseline agent on QNX 8.0 under QEMU, one run (`docs/evidence/stability-30min-qemu.txt`): agent alive at the end, 36,000 frames received, 1,513 of 900,000 periods missed, worst response 505.9 us, worst jitter 100.8 ms (cause not investigated), memory not measured.

## v2.6.6 (2026-12-05)
- Evidence: kernel trace of the baseline (agent without stress), 3 s, decoded and analysed: 0 contended locks, no false alarm (`docs/evidence/analyzer-baseline-qemu.txt`). One run. The table cells "not traced" for the baseline in the three-run tables are unchanged, because those tables describe the three repeated runs.

## v2.6.5 (2026-12-05)
- Documentation only: a "Related work" section in JUDGES and DEVPOST. It points to the manual System Profiler method in the QNX documentation and says what RT-Sentinel adds (automatic verdict per blocked lock, live dashboard, plain-language explanation, fix check). It states that no claim of being first or unique is made, and that the web check was partial.

## v2.6.4 (2026-12-05)
- Documentation only: README, JUDGES and DEVPOST now open with the real-world context (vehicles, robotics, industrial automation, medical devices depend on deterministic timing) and state that it is background, not a claim of testing in those domains. DEVPOST has a new table "Where to look in the code". JUDGES version row corrected (was v2.5).

## v2.6.3 (2026-12-05)
- Evidence: the dashboard was run by the author against the live agent on QNX 8.0 under QEMU in stress mode with priority inheritance ON (`--stress-test --pi`). The page showed link live, worst response 3.04 ms, worst jitter about 2 ms, 14 missed periods in the last second, and thread 3 as "10 to 50 (boosted)". The status badge stays ALERT because 3 ms is above the 1 ms threshold. Screenshots: `docs/evidence/dashboard-live-pi-status.png`, `docs/evidence/dashboard-live-pi-analysis.png`.
- The analysis panel in the screenshot comes from `--report` built from the recorded excerpt `tests/fixtures/excerpt_pi.txt` (1 contended lock, BOUNDED_BLOCKING, mean wait 3011.5 us), not from a trace taken during the live session. A first attempt showed the report of the run without PI next to the PI-ON pill; it was replaced before the evidence was taken.
- One session only. No long-run test.

## v2.6.2 (2026-12-05)
- Dashboard: the status badge, the worst response, the worst jitter and the missed periods now cover the last second (20 frames) instead of the last frame. Run against the live agent in stress mode, the single-frame values flickered between ALERT and OK because some 50 ms frames contain no blocked lock. The chart still shows every frame.
- The dashboard was run by the author against the live agent on QNX 8.0 under QEMU (stress test without PI): link live, ALERT, worst response about 21 ms, thread 3 constant at priority 10. The run with priority inheritance and the evidence screenshot follow in the next version.

## v2.6.1 (2026-12-05)
- The dashboard was started by the author with `--replay bench/runs/v13_nopi.jsonl` (recorded frames of the stress run without priority inheritance) and shown in Chrome: status ALERT, worst response 21.1 ms, 208 of 300 frames above the 1 ms threshold, priority inheritance OFF, thread 3 constant at priority 10. Screenshot: `docs/evidence/dashboard-replay-v13_nopi.png`. Run against the live agent is still PENDING.
- Fixed the README row that said 8 dashboard tests; there are 9.

## v2.6 (2026-12-04)
- New live dashboard `host/dashboard/sentinel_dashboard.py` (standard library only): reads frames from the agent or from a recorded `.jsonl`, serves one page on 127.0.0.1 with a real-time chart of worst response and worst jitter (logarithmic scale, alert threshold line), a green/red status badge, the thread priorities with priority-boost detection, and the analyzer report with its explanation (`--report`). Server-sent events; the page loads nothing from the network; foreign Host headers are refused.
- 9 new unit tests (30 in total): alert threshold, bad frames, bounded history, replay, server-sent events, Host check, live TCP source, report loading.
- Not done by this version: a run with the real agent and with the real recordings (PENDING); the evidence screenshot will be added after that run.

## v2.5 (2026-12-03)
- New `docs/DEVPOST.md`: the text for the Devpost form, with the numbers copied from `bench/REPEATS.md` and the limits stated. `JUDGES.md` version line corrected (it still said v1.5).

## v2.4 (2026-12-03)
- Documentation only. Recorded what the two local models answered in `docs/evidence/explain-local-llm.txt`: one reversed the priority-inheritance direction, the other copied the rule-based text. Conclusion kept in the docs: the rule-based text is the authoritative output; the model text is optional and unverified.

## v2.3 (2026-12-03)
- `host/explain/explain_trace.py --local`: ask a model served on the same computer (Ollama, default `http://localhost:11434`, default model `nemotron-3-nano:4b`; `--local-model`, `--local-url`). Refuses a non-local address. Falls back when the server rejects the `think` switch.
- New prompt for both `--local` and `--ai`: the model only rewrites the rule-based text and is told the roles of waiter and holder, after the first test showed two 4B models misstating the facts. Model output is always printed after the rule-based text with a warning.
- 3 new unit tests (21 in total): local call with a fake server, address check, non-local address refused.
- Evidence: `docs/evidence/explain-local-llm.txt` (output of both Nemotron models on the fixture, with run times).

## v2.2 (2026-12-03)
- New `host/explain/explain_trace.py`: reads the analyzer's `--json` file and prints a plain-language explanation built by fixed rules from its numbers (offline). `--html FILE` writes a one-file HTML report (works in light and dark mode, loads nothing from the network). `--ai` optionally sends a numbers-only summary to a remote model API (key from an environment variable); this part has not been called live (NOT MEASURED).
- 9 new unit tests (`tests/test_explain_trace.py`), including a check that the summary sent to the API has no mutex address or process id, and that HTML is escaped.
- Evidence on the trace fixtures: `docs/evidence/explain-fixtures.txt`, `docs/evidence/dashboard-sample.html`.
- `PRIVACY.md`, `THIRD_PARTY.md`, `README.md`, `JUDGES.md`, `docs/KNOWN_LIMITATIONS.md` updated; the earlier statement "no AI is called" now says "not by default".

## v2.1 (2026-12-03)
- Clean-clone check: the repository (commit 24e5c65) was cloned into an empty folder and built with the QNX SDP 8.0 toolchain. The agent binary has the same md5 as the binary that was measured and run on the guest (5f990abd403f7271c1316d61308194ba), so the comment-only changes of v1.5 did not change the measured code. The resource manager builds (15,376 bytes). The 9 analyzer tests and `scripts/doc_check.py` pass in the clone. Evidence: `docs/evidence/clean-clone-build.txt`.
- Not done by this check: the codelab steps that run on the QNX guest were not re-run from the clone; they are from the author's own runs.
- The agent build prints one compiler warning (`spin_us` defined but not used). It is left as it is, so that the measured binary stays unchanged. Recorded in `docs/KNOWN_LIMITATIONS.md`.

## v2.0 (2026-12-03)
- New QNX resource manager `resmgr/src/sentinel_resmgr.c` (build: `cd resmgr && make`). It registers `/dev/sentinel`; `cat /dev/sentinel` returns the latest telemetry frame of the agent. A reader thread takes the frames from the agent's TCP port and tells the dispatch thread with `MsgSendPulse()`. The agent itself is unchanged, so all earlier measurements stay valid.
- Run on QNX 8.0 (QEMU): `/dev/sentinel` appears as a character device, `seq` rose from 60 to 81 in one second, after the agent ended a read returned an error line instead of a stale frame, the resource manager reconnected to a new agent, and `/dev/sentinel` disappeared when the resource manager ended. Evidence: `docs/evidence/resmgr-qemu.txt` (output of `scripts/resmgr_demo.sh`).
- Cause of the earlier SIGTERM problem found by test: an agent with no connected client waits in `accept()` and does not react to SIGTERM; with a client it ends. Evidence: `docs/evidence/sigterm-no-client-qemu.txt`. Not fixed.
- Documentation updated: README (step 9, APIs, limits), `docs/QNX_EVIDENCE.md`, `docs/ARCHITECTURE.md`, `docs/KNOWN_LIMITATIONS.md`, `PRIVACY.md`, `JUDGES.md`, `CODELAB.md` (step 12).

## v1.6 (2026-12-03)
- Repeated runs: 3 per scenario (baseline, inversion, PI), each with 5 s of telemetry and a 3 s kernel trace analyzed automatically. New `scripts/guest_capture.sh` (guest) and `scripts/analyze_repeats.py` (host); results in `bench/REPEATS.md`, raw data in `bench/runs/repeats/`.
- Findings: with PI the lock holder (thread 3) is reported at priority 10 to 50 in all three runs, and at 10 in the inversion runs, so the priority boost is observed. Inversion: 40 to 41 blocked locks per trace, all `PRIORITY_INVERSION`, mean wait 21,860.2 us. PI: 42 to 43, all `BOUNDED_BLOCKING`, mean 3,027.6 us.
- Differences from the first measurements are reported, not hidden: repeated baseline 12.3 us (first: 39.7 us, different method); one inversion run reached 30,346.0 us, not explained by its trace.
- New evidence `docs/evidence/guest-qemu.txt` (`uname -a`, `pidin` of the agent on the guest). Stale statements in `bench/RESULTS.md`, `docs/evidence/TRACE_NOTES.md`, `docs/KNOWN_LIMITATIONS.md`, `docs/QNX_EVIDENCE.md`, `docs/ARCHITECTURE.md` and `JUDGES.md` updated. `scripts/doc_check.py` checks the new numbers.

## v1.5 (2026-12-02)
- Documentation for reviewers: `LICENSE` (MIT), `JUDGES.md`, `CODELAB.md`, `PRIVACY.md`, `THIRD_PARTY.md`, and under `docs/`: `ARCHITECTURE.md`, `QNX_EVIDENCE.md`, `KNOWN_LIMITATIONS.md`, `PROTOCOL.md`. README gains a reading order, the analyzer step and an AI-assistance disclosure.
- New `scripts/doc_check.py`: checks required files, relative links, placeholder and stale wording, private strings from `.git/sync-block-patterns` (values are never printed) and key numbers across documents.
- New evidence `docs/evidence/host-build.txt` (`qcc` targets, ELF type and md5 of the agent binary).
- `agent/src/rt_sentinel_agent.c`: comments only (default period 2000 us, verified-on-QEMU note, PRIO_NONE read-back note). No code change.
- `docs/PROTOCOL.md` now lists the `tick_us` field and says `seq` counts since the agent started.

## v1.4 (2026-12-02)
- New host tool `host/analyzer/trace_analyzer.py` (Python standard library only). It reads the text output of `traceprinter`, finds contended `SYNC_MUTEX_LOCK` calls, names the waiter, the lock holder and the other threads of the process that ran while the waiter was blocked, and gives a verdict (`PRIORITY_INVERSION`, `INVERSION_CANDIDATE`, `BOUNDED_BLOCKING`, `UNKNOWN_HOLDER`). Priorities are not in the trace, so they are used only when supplied with `--prio`.
- Unit tests in `tests/test_trace_analyzer.py` (9 tests, fixtures in `tests/fixtures/`).
- Run on the two full 3 s QEMU traces from v1.3: no PI gave 40 contended locks, all `PRIORITY_INVERSION`, mean wait 21,191.0 us, max 21,317.3 us; PI gave 42 contended locks, all `BOUNDED_BLOCKING`, mean 3,031.0 us, max 3,072.0 us. Evidence: `docs/evidence/analyzer-nopi-qemu.txt`, `docs/evidence/analyzer-pi-qemu.txt`.
- Limits recorded in `docs/evidence/TRACE_NOTES.md`.

## v1.3 (2026-12-02)
- Gate A (kernel trace) passed on the QNX 8.0 QEMU image: `tracelogger` records and the host `traceprinter` decodes scheduling and mutex events (`THMUTEX`, `THRUNNING`, `SYNC_MUTEX_LOCK` with the mutex address).
- Trace of the inversion scenario: the sampler's blocked `SYNC_MUTEX_LOCK` call took about 21 ms without PI and about 3 ms with PI (first four lock/exit pairs of each trace). The excerpt shows the hog running while the lock holder waits (no PI) and the holder running first (PI).
- New evidence: `docs/evidence/TRACE_NOTES.md`, `trace-excerpt-nopi-qemu.txt`, `trace-excerpt-pi-qemu.txt`. Raw `.kev` files are not committed (`scripts/sync.sh` blocks them by design).
- Known limits recorded: one capture per scenario, trace lines carry no thread name or priority, `kill` (SIGTERM) did not end the agent cleanly in one test.

## v1.2 (2026-12-01)
- Deterministic priority-inversion scenario: the hog thread is released by a semaphore only after the low-priority thread has taken the lock, so inversion no longer depends on timing luck.
- Agent prints a few `diag:` lines (mutex protocol read-back, lock hold time, preemption count) to stderr to show the mechanism.
- First measured results on QNX 8.0 (QEMU): inversion raises worst sampler response to ~27 ms; PTHREAD_PRIO_INHERIT cuts it to ~3.6 ms. See `bench/RESULTS.md`.
- New evidence: `docs/evidence/priority-inversion-diag-qemu.txt`.

## v1.1 (2026-12-01)
- First run on a QNX 8.0 QEMU guest: agent builds with qcc, runs with no warnings, streams telemetry to the host over TCP.
- Finding (`docs/evidence/tickprobe-qemu.txt`): the guest clock tick is 1 ms; relative sleeps shorter than 1 ms take about 1 ms and a 1 ms request takes about 2 ms; periodic absolute timers keep the right average rate but wake up on tick boundaries.
- Agent: default period 2000 us (2 ticks), reads the tick with `ClockPeriod()`, warns when period < 2 ticks, adds `tick_us` to the frame.
- Host: default alert threshold 1000 us.
- New `agent/tools/tickprobe.c`.

## v1 (2026-11-29)
- QNX 8.0 C agent: ClockCycles jitter/response sampler, JSON telemetry over TCP 9090, `--stress-test` (priority inversion) and `--pi` (priority inheritance).
- Python host collector with live stats, threshold alert, optional JSONL log.
- `scripts/verify_env.sh` and `scripts/sync.sh`.
- Status: not yet verified on a QNX 8.0 target.

## Planned
- v2: resource manager `/dev/sentinel`, pulses.
- v3: AI explanation, dashboard.
- v4: codelab, evidence docs, demo video, submission.
