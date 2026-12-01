# Changelog

## v1 (2026-11-29)
- QNX 8.0 C agent: ClockCycles jitter/response sampler, JSON telemetry over TCP 9090, `--stress-test` (priority inversion) and `--pi` (priority inheritance).
- Python host collector with live stats, threshold alert, optional JSONL log.
- `scripts/verify_env.sh` and `scripts/sync.sh`.
- Status: not yet verified on a QNX 8.0 target.

## Planned
- v2: verified on QEMU, measured baseline/inversion/PI numbers, resource manager `/dev/sentinel`.
- v3: trace analyzer, AI explanation, dashboard.
- v4: codelab, evidence docs, demo video, submission.
