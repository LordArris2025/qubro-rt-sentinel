# Qubro RT-Sentinel

**Find and fix priority inversion on QNX 8.0, with numbers from the kernel trace.**

Real-time embedded systems used in vehicles, robotics, industrial automation and medical devices depend on deterministic timing, not on average throughput alone: a task that is usually fast but sometimes very late is a defect. This is general background for why timing tools matter. RT-Sentinel has not been run on any vehicle, robot, industrial controller or medical device; everything measured here comes from a QNX 8.0 guest under QEMU.

A native C agent for QNX SDP 8.0 measures real-time scheduling jitter with `ClockCycles()` and streams it to a Python host tool. A stress mode reproduces priority inversion on purpose, and `--pi` applies the fix (`PTHREAD_PRIO_INHERIT`). The QNX kernel trace (`tracelogger` + `traceprinter`) shows the same event from the kernel's side.

| | |
|---|---|
| Hackathon | QNX 8.0 Global Hackathon, category Developer Tooling & Host Tools |
| QNX version | QNX SDP 8.0 (target OS 8.0.0, `x86pc`) |
| Target | QEMU guest, x86_64 (Quick Start image, `mkqnximage`) |
| Toolchain | `qcc`, variant `gcc_ntox86_64` |
| Host | Linux x86_64 with KVM, Python 3.9+ (standard library only) |
| License | GNU AGPL-3.0, see [LICENSE](LICENSE) |
| Version | v2.6.12, see [CHANGELOG.md](CHANGELOG.md) |

## Documents (reading order)

1. [JUDGES.md](JUDGES.md): one page, rule -> evidence -> status
2. [CODELAB.md](CODELAB.md): step-by-step tutorial, from build to kernel-trace proof
3. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): components, threads, analyzer algorithm
4. [docs/QNX_EVIDENCE.md](docs/QNX_EVIDENCE.md): every QNX API and tool, by file and function
5. [bench/RESULTS.md](bench/RESULTS.md) and [docs/evidence/TRACE_NOTES.md](docs/evidence/TRACE_NOTES.md): measured numbers and how they were obtained
6. [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md), [docs/PROTOCOL.md](docs/PROTOCOL.md), [PRIVACY.md](PRIVACY.md), [THIRD_PARTY.md](THIRD_PARTY.md)

## Status (what is verified and what is not)

Status words: **VERIFIED** = observed on a QNX 8.0 guest and the evidence is in this repository. **PENDING** = not done yet. **NOT MEASURED** = deliberately not claimed.

| Item | Status | Evidence |
|---|---|---|
| Agent builds with `qcc` and runs on QNX 8.0 (QEMU) | VERIFIED | [bench/RESULTS.md](bench/RESULTS.md), [docs/evidence/](docs/evidence/) |
| Telemetry reaches the host over TCP 9090 | VERIFIED | `bench/runs/*.jsonl` |
| Priority inversion reproduced, and fixed with priority inheritance | VERIFIED (QEMU) | [bench/RESULTS.md](bench/RESULTS.md), [docs/evidence/priority-inversion-diag-qemu.txt](docs/evidence/priority-inversion-diag-qemu.txt) |
| Kernel trace captured and decoded on the QEMU image | VERIFIED | [docs/evidence/TRACE_NOTES.md](docs/evidence/TRACE_NOTES.md) |
| Clock tick of the guest is 1 ms | VERIFIED | [docs/evidence/tickprobe-qemu.txt](docs/evidence/tickprobe-qemu.txt) |
| Automatic trace analyzer (`host/analyzer/trace_analyzer.py`): names the blocked thread, the lock holder and the thread that ran meanwhile | VERIFIED | [no PI](docs/evidence/analyzer-nopi-qemu.txt), [PI](docs/evidence/analyzer-pi-qemu.txt), unit tests in `tests/` |
| Resource manager `/dev/sentinel` with pulses (`resmgr/`) | VERIFIED (QEMU) | [docs/evidence/resmgr-qemu.txt](docs/evidence/resmgr-qemu.txt) |
| Explanation of an analyzer result, rule-based, offline (`host/explain/explain_trace.py`) | VERIFIED (unit tests, trace fixtures) | [docs/evidence/explain-fixtures.txt](docs/evidence/explain-fixtures.txt) |
| Live dashboard (`host/dashboard/sentinel_dashboard.py`): real-time chart of response and jitter, green/red status, thread priorities, analyzer report | 9 unit tests: VERIFIED; replay of the recorded frames of the stress run without PI (`bench/runs/v13_nopi.jsonl`) in a browser: VERIFIED; run against the live agent on QNX 8.0 in stress mode with priority inheritance ON (one session by the author): VERIFIED | [replay screenshot](docs/evidence/dashboard-replay-v13_nopi.png), [live PI status](docs/evidence/dashboard-live-pi-status.png), [live PI analysis](docs/evidence/dashboard-live-pi-analysis.png), [tests/test_dashboard.py](tests/test_dashboard.py) |
| Static one-file HTML report generated from the analyzer JSON | VERIFIED (generated from the fixtures; opened by the author in a browser: see evidence) | [docs/evidence/dashboard-sample.html](docs/evidence/dashboard-sample.html) |
| Optional local-model explanation: `--local` asks a model served on the same computer (Ollama; run with `nemotron-3-nano:4b` and `nemotron-mini:4b`) to rewrite the rule-based text | VERIFIED that it runs (host, GTX 1060 3 GB); answer quality NOT guaranteed | [docs/evidence/explain-local-llm.txt](docs/evidence/explain-local-llm.txt) |
| Optional remote-model explanation: `--remote` sends a numbers-only summary to the Meta Model API (Muse Spark 1.3) | VERIFIED (one run, one input) | one live call on 2026-12-06 returned a correct rewrite, see `docs/evidence/explain-remote-muse-spark.txt`; request and parsing are also unit-tested with a fake connection |
| Repeated runs (3 per scenario) with spread | VERIFIED (QEMU) | [bench/REPEATS.md](bench/REPEATS.md), raw data in `bench/runs/repeats/` |
| Priority boost with PI observed | VERIFIED (QEMU) | thread 3 reports priority 10 to 50 with PI and 10 to 10 without ([bench/REPEATS.md](bench/REPEATS.md)); base priorities in [docs/evidence/guest-qemu.txt](docs/evidence/guest-qemu.txt) |
| Public repository | VERIFIED (stated by the author) | the repository is public |
| Demo video (YouTube, 2:50) | VERIFIED (public visibility stated by the author) | https://youtu.be/2m06sfNJhA4 |
| Real hardware (Raspberry Pi 4 or x86 board) | NOT MEASURED | all numbers below are QEMU numbers |
| `make ARCH=aarch64` | NOT MEASURED | the Makefile has the variant; never built |

## Results (QNX 8.0 on QEMU)

First measurements, 2026-12-01, one run per scenario:

| Scenario | Sampler response, max | Missed periods per frame |
|---|---|---|
| Baseline | 39.7 us | 0.08 |
| Priority inversion (`--stress-test`) | about 21 ms typical, 27.0 ms worst | 7.2 |
| With priority inheritance (`--stress-test --pi`) | 3.1 to 3.56 ms | 0.9 |

Kernel trace of the blocked `SYNC_MUTEX_LOCK` call (first four lock/exit pairs of each trace, cycles converted with `TRACE_CYCLES_PER_SEC`): about **21.1 to 21.3 ms without PI** and about **3.01 to 3.03 ms with PI**. Without PI the trace shows the middle-priority hog running while the low-priority lock holder waits; with PI the holder runs first. Details and the raw event lines: [docs/evidence/TRACE_NOTES.md](docs/evidence/TRACE_NOTES.md).

**Repeated runs, 2026-12-03** (3 runs per scenario, agent v1.2, collector on the guest, mean of the runs with min to max; method and raw data in [bench/REPEATS.md](bench/REPEATS.md)):

| Scenario | Sampler response, max | Contended locks per 3 s trace | Mean wait of a blocked lock |
|---|---|---|---|
| Baseline | 12.3 us (8.6 to 19.4) | not traced | not traced |
| Priority inversion (`--stress-test`) | 25,034.9 us (22,357.6 to 30,346.0) | 40 to 41, all `PRIORITY_INVERSION` | 21,860.2 us |
| With priority inheritance (`--stress-test --pi`) | 3,124.8 us (3,064.9 to 3,227.8) | 42 to 43, all `BOUNDED_BLOCKING` | 3,027.6 us |

A baseline kernel trace (agent without stress, one run, 3 s) was analysed on 2026-12-05: 0 contended locks, so the analyzer raised no false alarm in that run ([evidence](docs/evidence/analyzer-baseline-qemu.txt)). One run only.

A 30-minute run of the agent without stress (QEMU, one run, 2026-12-05): the agent was still running at the end, all 36,000 telemetry frames arrived, 1,513 of 900,000 sampler periods were missed (0.17 %), the worst response was 505.9 us, and the worst jitter was 100.8 ms (at least one stall, cause not investigated). Memory use was not measured ([evidence](docs/evidence/stability-30min-qemu.txt)).

In the telemetry of all three PI runs the lock holder (thread 3) reports priority 10 to 50, so the inherited priority is observed; in the inversion runs it stays at 10. The repeated baseline is lower than the first one (12.3 us against 39.7 us) because the method differs (agent v1.2 and a collector on the guest, not TCP to the host); one inversion run reached 30,346.0 us, which its trace does not explain (longest blocked lock 21,384.5 us).

Automatic analysis of the full 3 s traces of the first capture (v1.4): without PI, 40 contended locks, all `PRIORITY_INVERSION`, mean wait 21,191.0 us, max 21,317.3 us; with PI, 42 contended locks, all `BOUNDED_BLOCKING`, mean 3,031.0 us, max 3,072.0 us. Reports: [no PI](docs/evidence/analyzer-nopi-qemu.txt), [PI](docs/evidence/analyzer-pi-qemu.txt).

Caveats for the first measurements: one run per scenario, runs of different length, one 84.7 ms baseline outlier (probably QEMU host scheduling), baseline recorded with agent v1.1. Three repeated runs show spread but are too few for confidence intervals. Full list in [bench/RESULTS.md](bench/RESULTS.md). QEMU numbers are not hardware numbers.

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

## Build and run (the path that was tested)

All commands below were run on Manjaro Linux x86_64 with SDP 8.0 in `~/qnx800`.

**1. Build the agent (host, bash).** The SDP environment script works in bash only.

```bash
source ~/qnx800/qnxsdp-env.sh
./scripts/verify_env.sh
cd agent && make            # -> build/x86_64/rt_sentinel_agent
```

**2. Boot the QNX 8.0 guest (host).**

```bash
cd ~/qnx800/images/qemu/qemu
mkqnximage --run
```

**3. Give host and guest an address.** `mkqnximage` creates `tap0`/`br0` but the guest gets no DHCP lease, so use static addresses. If `ip -d link show tap0` shows `master br0`, use `br0` below, otherwise `tap0`.

```bash
# host
sudo ip link set br0 up
sudo ip addr add 172.31.1.1/24 dev br0
sudo iptables -I INPUT -s 172.31.1.0/24 -p tcp --dport 8000 -j ACCEPT
# guest (QEMU window, terminal)
ifconfig vtnet0 inet 172.31.1.11 netmask 255.255.255.0
ping -c 2 172.31.1.1
```

**4. Copy the binary to the guest over HTTP** (SSH with the default credentials was refused on this image).

```bash
# host
cd agent/build/x86_64 && python3 -m http.server 8000 --bind 172.31.1.1
# guest
cd /tmp
python3 -c "import urllib.request as u; u.urlretrieve('http://172.31.1.1:8000/rt_sentinel_agent','rt_sentinel_agent')"
chmod +x rt_sentinel_agent
```

**5. Run a scenario on the guest, and the collector on the host.**

```bash
# guest: pick one
/tmp/rt_sentinel_agent                      # baseline
/tmp/rt_sentinel_agent --stress-test        # priority inversion
/tmp/rt_sentinel_agent --stress-test --pi   # with priority inheritance
# host
python3 host/sentinel_host.py --host 172.31.1.11 --log run.jsonl
```

The first agent line shows the settings, for example `rt_sentinel_agent: cps=... period=2000us tick=1000us port=9090 stress=1 pi=0`. In stress mode a few `diag:` lines show the mutex protocol read-back and how long the lock was held (about 22 to 24 ms without PI, 3.4 to 4.9 ms with PI).

Options. Agent: `--port N` (default 9090), `--period-us N` (default 2000, two clock ticks), `--stress-test`, `--pi`. Host: `--host`, `--port`, `--threshold-us` (default 1000), `--log FILE`.

**6. Capture a kernel trace (guest), decode it (host).**

```bash
# guest, with the agent running in the background
tracelogger -s 3 -f /tmp/inv.kev
# host, after copying inv.kev over; traceprinter is in the SDP
traceprinter -f inv.kev > inv.txt
```

Raw `.kev` files are not committed (`scripts/sync.sh` refuses them by design); decoded excerpts are in `docs/evidence/`.

**7. Analyze the trace (host).** The trace has no thread priorities, so supply them (they are in the `threads` field of the telemetry frames: sampler tid 2 = 50, low tid 3 = 10, hog tid 4 = 30) and the agent's pid (from `pidin | grep rt_sentinel` on the guest).

```bash
python3 host/analyzer/trace_analyzer.py inv.txt --pid 761885 --prio 2=50 --prio 3=10 --prio 4=30
python3 -m unittest discover -s tests      # analyzer tests, no QNX needed
```

The report lists each blocked mutex lock with the waiter, blocked time, holder, the other threads that ran meanwhile and a verdict. A step-by-step version with expected output is in [CODELAB.md](CODELAB.md).

**8. Repeat the scenarios (guest, then host).** Copy `scripts/guest_capture.sh` to the guest the same way as the agent, then:

```bash
# guest: 3 runs of baseline, inversion and PI, with telemetry and kernel trace (about 2 minutes)
sh /tmp/guest_capture.sh 3
cd /tmp/cap && python3 -m http.server 8001
# host
source ~/qnx800/qnxsdp-env.sh
python3 scripts/analyze_repeats.py --fetch http://172.31.1.11:8001 --dir /tmp/cap --out bench/REPEATS.md
```

**9. Read the telemetry through `/dev/sentinel` (host builds, guest runs).** The resource manager registers `/dev/sentinel`; any process on the guest can then `cat` it and gets the latest frame of the agent.

```bash
# host
source ~/qnx800/qnxsdp-env.sh
cd resmgr && make                        # -> build/x86_64/sentinel_resmgr
# copy sentinel_resmgr and scripts/resmgr_demo.sh to the guest as in step 4, then on the guest (root):
sh /tmp/resmgr_demo.sh                   # starts agent + resource manager, reads, ends the agent, restarts it
cat /dev/sentinel                        # while both run: one JSON frame
```

While `sentinel_resmgr` runs it is the agent's only TCP client, so the host collector cannot connect to the same agent at the same time. Output of our run: [docs/evidence/resmgr-qemu.txt](docs/evidence/resmgr-qemu.txt).

**10. Explain a result and make an HTML report (host).**

```bash
python3 host/analyzer/trace_analyzer.py trace.txt --prio 1=40 --prio 2=50 --prio 3=10 --prio 4=30 --json result.json
python3 host/explain/explain_trace.py result.json --html report.html     # offline, rule-based
python3 host/explain/explain_trace.py result.json --local --local-model nemotron-3-nano:4b   # optional, local Ollama, nothing leaves the computer
META_API_KEY=... python3 host/explain/explain_trace.py result.json --remote   # optional, sends a numbers-only summary to the Meta Model API
```

The text is produced by fixed rules from the numbers in `result.json`. `--local` and `--remote` are off by default; a model only rewrites the rule-based text and its output is always printed after it with a warning that it can be wrong; it sends only counts, times, thread numbers and priorities (no process ids, no addresses, no trace file) and reads the key from the environment, never from a file. See [PRIVACY.md](PRIVACY.md).

**11. Live dashboard (host).** One page with a real-time chart (logarithmic scale), a green/red status badge, the thread priorities (a range such as 10 to 50 shows a priority boost) and, optionally, the analyzer report with its explanation.

```bash
python3 host/dashboard/sentinel_dashboard.py --host 172.31.1.11 --report /tmp/r_nopi.json   # live agent
python3 host/dashboard/sentinel_dashboard.py --replay bench/runs/v13_nopi.jsonl --loop      # recorded frames
# then open http://127.0.0.1:8080 in a browser
```

The agent serves one TCP client at a time, so stop `sentinel_host.py` and `sentinel_resmgr` before starting the dashboard on a live agent. The page loads nothing from the network and the server listens on 127.0.0.1 only.

## QNX APIs and tools used

In [agent/src/rt_sentinel_agent.c](agent/src/rt_sentinel_agent.c): `ClockCycles()`, `ClockPeriod()`, `SYSPAGE_ENTRY(qtime)`, `SchedGet()`, `pthread_setschedparam()` (`SCHED_FIFO`), `ThreadCtl(_NTO_TCTL_RUNMASK)`, `devctl()` with `DCMD_PROC_INFO` and `DCMD_PROC_TIDSTATUS` on `/proc/self/as`, `pthread_mutexattr_setprotocol()` (`PTHREAD_PRIO_NONE` / `PTHREAD_PRIO_INHERIT`), `clock_nanosleep()`.

In [resmgr/src/sentinel_resmgr.c](resmgr/src/sentinel_resmgr.c): `dispatch_create()`, `resmgr_attach()`, `iofunc_func_init()`, `iofunc_attr_init()`, `iofunc_read_verify()`, `pulse_attach()`, `message_connect()`, `MsgSendPulse()`, `dispatch_block()`, `dispatch_handler()`.

Tools: `qcc`, `mkqnximage`, `tracelogger` (guest), `traceprinter` (host SDP), `pidin`.

## Design notes and limits

- The sampler thread runs at `SCHED_FIFO` 50 and wakes every `--period-us`. The guest clock tick is 1 ms, so timing below about 1 ms is quantised on this image; the default period is therefore 2 ticks.
- In stress mode all threads are pinned to CPU 0 so the inversion repeats: low thread (FIFO 10) holds the mutex and needs 3 ms of CPU inside it, the hog (FIFO 30) burns 20 ms, the sampler (FIFO 50) locks the same mutex every period.
- One host client at a time. A stale `sentinel_host.py` steals the connection (`pkill -f sentinel_host.py`). While `sentinel_resmgr` runs it is that client.
- `kill` (SIGTERM) does not end an agent that has **no client connected**: its main thread is blocked in the socket call `accept()` (inferred from state `REPLY` on `io-sock`) and the signal does not interrupt it, so it keeps TCP 9090. With a client connected SIGTERM works. `kill -9` always works. Output: [docs/evidence/sigterm-no-client-qemu.txt](docs/evidence/sigterm-no-client-qemu.txt). Not fixed, so that the measured binary stays unchanged.
- With PI the response is not back at baseline: the sampler still waits for the 3 ms critical section itself. That residual is expected.

## Repository layout

```
agent/src/rt_sentinel_agent.c   QNX target agent (C)
agent/Makefile                  qcc build
agent/tools/tickprobe.c         clock tick probe
resmgr/src/sentinel_resmgr.c    /dev/sentinel resource manager (C, QNX)
host/sentinel_host.py           Python collector (alerts, JSONL log)
host/analyzer/trace_analyzer.py trace analyzer (traceprinter text -> report)
host/explain/explain_trace.py   host: explanation text and HTML report from the analyzer JSON
host/dashboard/sentinel_dashboard.py  host: live dashboard (stdlib web server, SSE, canvas chart)
tests/                          analyzer and explain unit tests, trace fixtures
scripts/verify_env.sh           checks qcc and QEMU/KVM
scripts/sync.sh                 commit helper with secret scan
scripts/doc_check.py            documentation check (links, placeholders, numbers)
scripts/guest_capture.sh        guest: repeated runs with telemetry and kernel trace
scripts/analyze_repeats.py      host: decode, analyze, summarize the repeated runs
scripts/resmgr_demo.sh          guest: end-to-end demo of /dev/sentinel
bench/RESULTS.md, bench/runs/   measured results and raw telemetry
bench/REPEATS.md                repeated runs (generated), raw data in bench/runs/repeats/
docs/evidence/                  traces, probes, diagnostic output, analyzer reports
docs/                           ARCHITECTURE, QNX_EVIDENCE, KNOWN_LIMITATIONS, PROTOCOL
JUDGES.md, CODELAB.md           documents for reviewers
PRIVACY.md, THIRD_PARTY.md, LICENSE
CHANGELOG.md
```

## AI assistance disclosure

This project was developed with AI coding and documentation assistance. Builds, measurements and kernel traces were run by the author on QNX. By default the tool calls no AI model; the optional `--remote` flag of `host/explain/explain_trace.py` calls the Meta Model API (see [PRIVACY.md](PRIVACY.md)). Details in [THIRD_PARTY.md](THIRD_PARTY.md).

## License and trademarks

GNU Affero General Public License v3.0 (AGPL-3.0), see [LICENSE](LICENSE). Copyright (c) 2026 LordArris2025. QNX is a trademark of BlackBerry Limited. This is an independent community project, not affiliated with or endorsed by BlackBerry or QNX. No license keys, credentials or personal data are stored in this repository.
