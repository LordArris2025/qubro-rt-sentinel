# Qubro RT-Sentinel

**Find and fix priority inversion on QNX 8.0.**

A native C agent for QNX SDP 8.0 measures real-time scheduling jitter with `ClockCycles()` and streams it to a Python host tool. A built-in stress mode reproduces priority inversion, and `--pi` shows the fix.

> **Version: v1 (bring-up).** Code is written but not yet verified on a QNX 8.0 target. See [CHANGELOG.md](CHANGELOG.md).

| | |
|---|---|
| Category | Developer Tooling & Host Tools |
| QNX version | QNX SDP 8.0 |
| Target | QEMU guest, x86_64 (aarch64: `make ARCH=aarch64`) |
| Toolchain | `qcc` (QNX SDP 8.0), `-Vgcc_ntox86_64` |
| Host | Python 3.9+ on Linux |
| License | MIT |

## Build and run

```bash
source ~/qnx800/qnxsdp-env.sh
./scripts/verify_env.sh                       # checks qcc, QEMU/KVM
cd agent && make                              # -> build/x86_64/rt_sentinel_agent

scp build/x86_64/rt_sentinel_agent <user>@<guest_ip>:/tmp/
# on the QNX guest (as root):
#   /tmp/rt_sentinel_agent                    baseline
#   /tmp/rt_sentinel_agent --stress-test      priority inversion
#   /tmp/rt_sentinel_agent --stress-test --pi with priority inheritance

# on the host
python3 host/sentinel_host.py --host <guest_ip> --threshold-us 100
```

Agent options: `--port N` (9090), `--period-us N` (1000), `--stress-test`, `--pi`.

## QNX APIs used (agent/src/rt_sentinel_agent.c)

`ClockCycles()`, `SYSPAGE_ENTRY(qtime)`, `SchedGet()`, `pthread_setschedparam()` (SCHED_FIFO), `ThreadCtl(_NTO_TCTL_RUNMASK)`, `devctl()` with `DCMD_PROC_INFO` / `DCMD_PROC_TIDSTATUS` on `/proc/self/as`, `pthread_mutexattr_setprotocol()`, `clock_nanosleep()`.

## Layout

```
agent/     QNX target agent (C) + Makefile (qcc)
host/      Python host collector
scripts/   verify_env.sh, sync.sh
```

## License

MIT, see [LICENSE](LICENSE). QNX is a trademark of BlackBerry Limited; this is an independent community project, not affiliated with or endorsed by BlackBerry or QNX.
