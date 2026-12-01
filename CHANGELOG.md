# Changelog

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
- v2: resource manager `/dev/sentinel`, pulses, trace-gate decision.
- v3: trace analyzer, AI explanation, dashboard.
- v4: codelab, evidence docs, demo video, submission.
