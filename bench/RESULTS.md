# Benchmark results

Status: **VERIFIED on QNX 8.0 Quick Start QEMU guest** (x86_64, KVM, 8 vCPUs, 1 ms clock tick), 2026-12-01.
These are QEMU numbers, not hardware numbers. Absolute values will differ on real targets; the
*relationship* between the three runs is what this project demonstrates.

## Setup
- Agent: `agent/src/rt_sentinel_agent.c` (v1.2), sampler SCHED_FIFO/50, period 2000 us, frames every 50 ms.
- Priority-inversion scenario (`--stress-test`): low thread (FIFO/10) takes a mutex and needs 3 ms of CPU
  inside it; a hog thread (FIFO/30) is released the moment the lock is taken and burns 20 ms; the sampler
  (FIFO/50) locks the same mutex every period. Low, hog and sampler are pinned to CPU 0.
- `--pi`: the same mutex uses PTHREAD_PRIO_INHERIT instead of PTHREAD_PRIO_NONE.
- Host: `host/sentinel_host.py --log ...`. Raw frames are in `bench/runs/`.
- Run length is approximate (frames x 50 ms): the runs were stopped by hand and are not identical in length,
  so compare per-frame rates, not totals.

## Results

| Run | Log file | Frames (~seconds) | Sampler response, max (us) | Missed periods | Missed per frame |
|---|---|---|---|---|---|
| Baseline (no stress, agent v1.1) | `baseline.jsonl` | 1311 (~66 s) | 39.7 | 110 | 0.08 |
| Priority inversion (`--stress-test`) | `v13_nopi.jsonl` | 1014 (~51 s) | 21 000 typical, 27 005 worst | 7330 | 7.2 |
| With priority inheritance (`--stress-test --pi`) | `v13_pi.jsonl` | 1588 (~79 s) | 3 100 to 3 560 (top 5) | 1429 | 0.9 |

Top-5 response maxima: inversion 27004.9, 25049.5, 24490.2, 23182.5, 22683.3 us; PI 3561.8, 3345.2, 3165.1, 3157.9, 3124.4 us.

- Priority inversion raised the worst sampler response from tens of microseconds to ~27 ms.
- Priority inheritance cut the worst case to ~3.6 ms, about 7.6x lower than without it, and missed periods per frame fell from 7.2 to 0.9.
- With PI the response is not back at baseline: the sampler still waits for the 3 ms critical section itself. That residual is expected.
- Direct evidence of the mechanism: `docs/evidence/priority-inversion-diag-qemu.txt` (lock held ~24 ms without PI, 3-5 ms with PI).

## Caveats (read these)
- Baseline had one 84.7 ms jitter outlier. It is most likely the QEMU guest being descheduled by the host, not QNX. Baseline p50 jitter was 166 us.
- The baseline above was recorded with agent v1.1. It was re-recorded with agent v1.2 in the repeated runs ([REPEATS.md](REPEATS.md)); the result is lower (12.3 us mean of three runs) and the method differs (collector on the guest, not over TCP), so both are kept.
- One run per scenario in the table above. Three repeated runs per scenario are in [REPEATS.md](REPEATS.md); that is still too few for confidence intervals.
- The guest clock tick is 1 ms (`docs/evidence/tickprobe-qemu.txt`), so timing below ~1 ms is quantised on this image.
- Earlier runs from the same day (named `stress`, `pi`, `v12_stress`, `v12_on_c0`) used an older scenario or a stale binary and are intentionally excluded.

## Not yet measured
- Real hardware (Raspberry Pi 4 / x86 board).

## Kernel trace and repeated runs
Kernel traces of the inversion and PI scenarios are analyzed in [../docs/evidence/TRACE_NOTES.md](../docs/evidence/TRACE_NOTES.md). Three repeated runs per scenario, with spread, are in [REPEATS.md](REPEATS.md).
