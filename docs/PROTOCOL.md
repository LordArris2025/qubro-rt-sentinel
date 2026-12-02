# Wire protocol (version 1)

The agent listens on TCP port 9090 (`--port` to change). After a client connects it sends one JSON object per line (`\n` terminated) every 50 ms. Timing fields are measured over the previous 50 ms window. The format is implemented in `build_frame()` in [../agent/src/rt_sentinel_agent.c](../agent/src/rt_sentinel_agent.c).

## Example frame

```json
{"v":1,"seq":42,"mono_ns":123456789012,"cycles":987654321098,"cps":3000282973,
 "period_us":2000,"tick_us":1000,"stress":true,"pi":false,"n":25,"missed":0,
 "jitter_us":{"min":0.40,"avg":6.10,"max":19800.00},
 "resp_us":{"avg":210.50,"max":19790.00},
 "sched":{"policy":"FIFO","prio":50},
 "proc":{"pid":1234,"threads":4,"utime_ns":812345678,"stime_ns":12345678},
 "threads":[{"tid":1,"prio":40,"policy":"FIFO","state":6}]}
```

The values above are illustrative, not measurements. Real frames are in `bench/runs/*.jsonl`.

## Fields

| Field | Type | Meaning |
|---|---|---|
| `v` | int | Protocol version (1) |
| `seq` | int | Frame counter since the agent started |
| `mono_ns` | int | `CLOCK_MONOTONIC` time in nanoseconds when the frame was built |
| `cycles` | int | `ClockCycles()` value at frame build |
| `cps` | int | Cycles per second (from the system page) |
| `period_us` | int | Nominal sampler period |
| `tick_us` | int | Clock tick in microseconds (0 if unknown) |
| `stress` | bool | Stress mode active |
| `pi` | bool | Priority inheritance enabled on the contended mutex |
| `n` | int | Number of sampler periods in this window |
| `missed` | int | Periods skipped because the sampler fell behind |
| `jitter_us` | object | `min`, `avg`, `max` of `abs(wake-to-wake time - period)` in microseconds |
| `resp_us` | object | `avg`, `max` of wake-to-work-done time in microseconds (includes mutex waits) |
| `sched` | object | Sampler policy name and priority from `SchedGet()` |
| `proc` | object or null | From `DCMD_PROC_INFO`: pid, thread count, user and system time in ns |
| `threads` | array | From `DCMD_PROC_TIDSTATUS`: tid, priority, policy name, raw state code (at most 16) |

## Notes

- `state` is the raw state code from the process manager; the host tool does not map it to names.
- If `n` is 0 the min and avg values are reported as 0.
- Clients must ignore unknown fields so the protocol can grow.
