# Codelab: find and fix priority inversion on QNX 8.0

**Goal:** by the end you will have measured scheduling jitter on a QNX 8.0 target, caused a priority inversion on purpose, fixed it with priority inheritance, and proven the cause from the kernel trace with an automatic analyzer.

**Time:** about 60 minutes. **Level:** beginner to intermediate C and Linux.

**Status:** every command and every expected number below comes from the author's own runs on QNX 8.0 under QEMU (2026-12-01 and 2026-12-02). The host side (build, analyzer tests, doc check) was re-run from a clean clone: see [docs/evidence/clean-clone-build.txt](docs/evidence/clean-clone-build.txt). The guest steps were not re-run from the clone. Numbers are QEMU numbers; yours will differ a little.

## What you need

- QNX SDP 8.0 installed in `~/qnx800` (non-commercial license from QNX Everywhere) and the QNX 8.0 Quick Start QEMU image
- A Linux x86_64 host with KVM and QEMU, and Python 3.9+. The host tools use only the standard library
- This repository cloned locally
- bash (the SDP environment script works in bash only)

## Step 1: check the environment and build the agent (host)

```bash
source ~/qnx800/qnxsdp-env.sh
./scripts/verify_env.sh
cd agent && make && cd ..
```

Expected: every check line starts with `[ OK ]` and none with `[FAIL]`. The result is `agent/build/x86_64/rt_sentinel_agent`; `file` on it reports an ELF 64-bit executable with interpreter `/usr/lib/ldqnx-64.so.2` (our build: 23,968 bytes, see [docs/evidence/host-build.txt](docs/evidence/host-build.txt)).

## Step 2: boot the QNX guest and give host and guest an address

Host:

```bash
cd ~/qnx800/images/qemu/qemu
mkqnximage --run
```

`mkqnximage` creates `tap0` and `br0`, but the guest gets no DHCP lease, so use static addresses. If `ip -d link show tap0` shows `master br0`, use `br0` below, otherwise `tap0`. In a second host terminal:

```bash
sudo ip link set br0 up
sudo ip addr add 172.31.1.1/24 dev br0
sudo iptables -I INPUT -s 172.31.1.0/24 -p tcp --dport 8000 -j ACCEPT
```

In the QEMU window (guest, root terminal):

```sh
ifconfig vtnet0 inet 172.31.1.11 netmask 255.255.255.0
ping -c 2 172.31.1.1
```

Expected: two replies from `172.31.1.1`.

## Step 3: copy the agent to the guest over HTTP

SSH with default credentials was refused on this image, so use HTTP. Host:

```bash
cd agent/build/x86_64 && python3 -m http.server 8000 --bind 172.31.1.1
```

Guest:

```sh
cd /tmp
python3 -c "import urllib.request as u; u.urlretrieve('http://172.31.1.1:8000/rt_sentinel_agent','rt_sentinel_agent')"
chmod +x rt_sentinel_agent
ls -l rt_sentinel_agent
```

Expected: `-rwxr-xr-x ... 23968 ... rt_sentinel_agent`.

## Step 4: measure the baseline

Guest:

```sh
/tmp/rt_sentinel_agent
```

Expected first line: `rt_sentinel_agent: cps=... period=2000us tick=1000us port=9090 stress=0 pi=0`. Host, in a new terminal:

```bash
python3 host/sentinel_host.py --host 172.31.1.11 --log baseline.jsonl
```

Expected: one line per 50 ms frame, tagged `OK`. In our baseline run the largest sampler response was 39.7 us and 0.08 periods per frame were missed ([bench/RESULTS.md](bench/RESULTS.md)). Stop the collector with Ctrl-C; it prints a summary. Stop the agent with Ctrl-C in the guest.

## Step 5: cause a priority inversion

Guest:

```sh
/tmp/rt_sentinel_agent --stress-test
```

Host:

```bash
python3 host/sentinel_host.py --host 172.31.1.11 --log inversion.jsonl
```

Expected: lines tagged `ALERT`, with `resp max` of about 21,000 us or more. In our run the sampler response was about 21 ms typical and 27.0 ms worst, with about 7.2 missed periods per frame. Also read the `diag:` lines on the guest: `hold_wall_us` for the low thread is about 22,000 to 24,000 us although its critical section needs only 3 ms of CPU ([docs/evidence/priority-inversion-diag-qemu.txt](docs/evidence/priority-inversion-diag-qemu.txt)).

## Step 6: understand why

Three threads, one mutex. The low thread (FIFO 10) holds it. The hog (FIFO 30) has no interest in the mutex but has higher priority than the holder, so it preempts the holder and runs for 20 ms. The sampler (FIFO 50) needs the mutex and waits, in effect, for the hog. A medium-priority thread delays a high-priority one although they share nothing. This is priority inversion. All three threads are pinned to CPU 0 so that it repeats every time. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Step 7: fix it with priority inheritance

Stop the agent (check with `pidin | grep rt_sentinel` that it is gone; if it is not, use `kill -9` followed by the pid, see the note at the end). Then:

```sh
/tmp/rt_sentinel_agent --stress-test --pi
```

and run the same host command with `--log pi.jsonl`. The agent now creates the mutex with `PTHREAD_PRIO_INHERIT`; the first `diag:` line shows `requested protocol INHERIT, attr readback 0`. Expected: the sampler response max drops to about 3.1 to 3.56 ms and 0.9 periods per frame are missed. The lines still say `ALERT` because 3 ms is above the default 1000 us threshold: the sampler still waits for the 3 ms critical section itself, and only the unbounded part is gone.

## Step 8: compare

| Run | Sampler response, max | Missed periods per frame |
|---|---|---|
| Baseline | 39.7 us | 0.08 |
| Priority inversion | about 21 ms typical, 27.0 ms worst | 7.2 |
| Priority inheritance | 3.1 to 3.56 ms | 0.9 |

These are our numbers from [bench/RESULTS.md](bench/RESULTS.md). Fill in your own three runs next to them.

## Step 9: prove the cause from the kernel trace

So far the agent measured itself. Now let the kernel say what happened. Guest, for the inversion case (the agent runs in the background so that the same terminal can record):

```sh
/tmp/rt_sentinel_agent --stress-test > /tmp/agent_nopi.log 2>&1 &
pidin | grep rt_sentinel
tracelogger -s 3 -f /tmp/inv_nopi.kev
```

The first column of the `pidin` line is the agent's pid; write it down. `tracelogger` records for 3 seconds. Stop the agent (`kill -9` followed by the pid), then repeat with `--stress-test --pi` and `-f /tmp/inv_pi.kev`, writing down that pid too. Copy the two files to the host. Guest:

```sh
cd /tmp && python3 -m http.server 8001
```

Host:

```bash
cd /tmp
curl -O http://172.31.1.11:8001/inv_nopi.kev
curl -O http://172.31.1.11:8001/inv_pi.kev
traceprinter -f /tmp/inv_nopi.kev > /tmp/inv_nopi.txt
traceprinter -f /tmp/inv_pi.kev > /tmp/inv_pi.txt
```

Our files were 1,429,635 and 1,600,607 bytes and decoded to 81,847 and 90,926 lines.

## Step 10: run the analyzer

The trace does not contain thread priorities, so tell the analyzer what the telemetry showed (the `threads` field of a frame in `inversion.jsonl`): sampler tid 2 = 50, low tid 3 = 10, hog tid 4 = 30. Set the two variables to the pids you wrote down in Step 9 (the values below are the ones from our captures).

```bash
NOPI_PID=761885
PI_PID=843805
python3 host/analyzer/trace_analyzer.py /tmp/inv_nopi.txt --pid $NOPI_PID --prio 2=50 --prio 3=10 --prio 4=30 --max-rows 3
python3 host/analyzer/trace_analyzer.py /tmp/inv_pi.txt --pid $PI_PID --prio 2=50 --prio 3=10 --prio 4=30 --max-rows 3
```

Each report lists the blocked locks (waiter, mutex, blocked time, holder, other threads that ran meanwhile, verdict) and ends with a summary. Expected from our first captures (2026-12-01):

| Trace | Contended locks | Verdicts | Mean wait | Max wait |
|---|---|---|---|---|
| No PI | 40 | 40 x `PRIORITY_INVERSION` | 21,191.0 us | 21,317.3 us |
| PI | 42 | 42 x `BOUNDED_BLOCKING` | 3,031.0 us | 3,072.0 us |

In the no-PI report the hog (tid 4) ran about 83 to 85 % of each blocked window while the holder (tid 3) ran about 3 ms: that is the inversion, seen from the kernel's side. In the PI report no third thread ran. Without `--prio` the first verdict becomes `INVERSION_CANDIDATE`, because the trace alone cannot prove the priorities. Our reports are in [docs/evidence/analyzer-nopi-qemu.txt](docs/evidence/analyzer-nopi-qemu.txt) and [docs/evidence/analyzer-pi-qemu.txt](docs/evidence/analyzer-pi-qemu.txt). The analyzer's own tests run without QNX: `python3 -m unittest discover -s tests`.

## Step 11: repeat the runs and look at the spread

One run can mislead. `scripts/guest_capture.sh` repeats baseline, inversion and PI three times on the guest. In every run it records 5 s of telemetry with a small collector on the guest, then a 3 s kernel trace of the same agent, then ends the agent with `kill -9`. Copy the script to the guest the same way as the agent in Step 3 (put it in the directory the HTTP server serves, for example `cp scripts/guest_capture.sh agent/build/x86_64/` on the host). Guest:

```sh
cd /tmp
python3 -c "import urllib.request as u; u.urlretrieve('http://172.31.1.1:8000/guest_capture.sh','guest_capture.sh')"
sh /tmp/guest_capture.sh 3
cd /tmp/cap && python3 -m http.server 8001
```

The capture takes about 2 minutes and prints one `== run ... ==` line per run. Host:

```bash
source ~/qnx800/qnxsdp-env.sh
python3 scripts/analyze_repeats.py --fetch http://172.31.1.11:8001 --dir /tmp/cap --out bench/REPEATS.md
```

The script fetches the files, decodes the six traces with `traceprinter`, runs the analyzer on each with the agent's pid and the base priorities seen in that run's telemetry, and prints a per-run table and a summary. Expected from our runs (2026-12-03, mean of 3 runs, min to max in brackets):

| Scenario | Sampler response, max | Contended locks per trace | Mean wait |
|---|---|---|---|
| Baseline | 12.3 us (8.6 to 19.4) | not traced | not traced |
| Priority inversion | 25,034.9 us (22,357.6 to 30,346.0) | 40 to 41, all `PRIORITY_INVERSION` | 21,860.2 us |
| Priority inheritance | 3,124.8 us (3,064.9 to 3,227.8) | 42 to 43, all `BOUNDED_BLOCKING` | 3,027.6 us |

The report also lists the priority range of every thread. With PI, thread 3 (the lock holder) reaches priority 50, the sampler's priority; without PI it stays at 10. That is the priority inheritance itself, seen in the telemetry. Our full report is [bench/REPEATS.md](bench/REPEATS.md); raw data is in `bench/runs/repeats/`.

## Step 12: read the telemetry through a QNX resource manager

`resmgr/` holds a small resource manager that registers the path `/dev/sentinel`. Any process on the guest can then read the latest agent frame with plain `open()` and `read()`, for example `cat`. Build it on the host (bash with the SDP environment) and copy it to the guest like the agent in Step 3, together with `scripts/resmgr_demo.sh` (put both in the directory the HTTP server serves):

```bash
source ~/qnx800/qnxsdp-env.sh
cd resmgr && make
cp build/x86_64/sentinel_resmgr ../scripts/resmgr_demo.sh ../agent/build/x86_64/
```

Guest (as root, no agent running):

```sh
cd /tmp
python3 -c "import urllib.request as u; [u.urlretrieve('http://172.31.1.1:8000/'+n,n) for n in ('sentinel_resmgr','resmgr_demo.sh')]"
chmod +x sentinel_resmgr
sh /tmp/resmgr_demo.sh
```

The demo takes about 15 seconds. Expected, in this order: `ls -l /dev/sentinel` shows a character device (`cr--r--r--`); two `cat /dev/sentinel` calls one second apart return JSON frames whose `seq` differs by about 20 (a frame every 50 ms); after the agent is ended with SIGTERM a read returns `{"v":1,"error":"no frame (agent not connected)"}`; after a new agent starts the resource manager reconnects on its own and reads work again; after the resource manager is ended `/dev/sentinel` is gone. Our run is in [docs/evidence/resmgr-qemu.txt](docs/evidence/resmgr-qemu.txt). While the resource manager runs it is the agent's only TCP client, so the host collector cannot connect to the same agent at the same time.

## Troubleshooting

- `qcc: command not found`: run `source ~/qnx800/qnxsdp-env.sh` in the same bash shell.
- `bind/listen: Address already in use` when restarting the agent: an agent with no client does not react to `kill` (SIGTERM) and keeps the port. Find it with `pidin | grep rt_sentinel`, end it with `kill -9` followed by the pid, then start again ([docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md)).
- Host prints `waiting for agent`: check the guest address (`ifconfig vtnet0`), that the agent is running, and the port.
- The host shows frames from an old collector or none: only one client at a time; stop stale collectors with `pkill -f sentinel_host.py`.
- Warning that `SCHED_FIFO` failed: run the agent as root on the guest.
- Port 8000 or 8001 already in use in the guest: use another port in both the server command and the `curl` address.

## Where to go next

Point the agent's contended mutex at a resource of your own and run the same three steps, or read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) to see how the analyzer decides its verdict.
