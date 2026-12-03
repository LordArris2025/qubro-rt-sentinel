# Known limitations

Kept honest on purpose. Update this file in the same commit as the change it describes.

| Area | Limitation | Status |
|---|---|---|
| Platform | All numbers come from one QNX 8.0 Quick Start image under QEMU/KVM. They are not hardware numbers; absolute values depend on the host | By design; hardware NOT MEASURED |
| Repeatability | The first measurements ([../bench/RESULTS.md](../bench/RESULTS.md)) are one run per scenario. The repeated runs ([../bench/REPEATS.md](../bench/REPEATS.md)) are 3 per scenario on one host on one day: enough to show spread, too few for confidence intervals | Open |
| Baseline | The first baseline (39.7 us, agent v1.1, collector on the host over TCP) and the repeated baseline (12.3 us, agent v1.2, collector on the guest) differ; the methods differ, so both are reported. The first baseline had one 84.7 ms outlier, probably QEMU host scheduling | Open |
| Unexplained spike | One inversion run reported a sampler response of 30,346.0 us, but the longest blocked lock in the trace of that run was 21,384.5 us. Telemetry (5 s) and trace (3 s) were recorded one after the other, not at the same time. Cause not investigated | Open |
| Trace size | The traces of 2026-12-03 are 2.6 to 2.8 MB, about twice the size of those of 2026-12-01 (1.4 to 1.6 MB). Cause not investigated; the analyzer handled both without change | Open |
| Collector load | The telemetry collector in the repeated runs is a Python process on the guest and uses some CPU; the stress threads are pinned to CPU 0, the collector is not | By design |
| Clock tick | The guest tick is 1 ms ([evidence/tickprobe-qemu.txt](evidence/tickprobe-qemu.txt)); timing below about 1 ms is quantised, so the default period is 2 ms | By design on this image |
| Priority inheritance | With `--pi` the response is about 3 ms, not baseline: the sampler still waits for the 3 ms critical section. PI removes the unbounded part only, so the host tool still alerts at its 1000 us threshold | By design |
| Analyzer: priorities | Priorities are not in the trace; the analyzer uses only what `--prio` supplies. Without it the best verdict is `INVERSION_CANDIDATE` | By design |
| Analyzer: holder | The holder is inferred from the thread running on the CPU at the matching unlock; `KER_CALL` lines carry no thread id | By design |
| Analyzer: scope | Looks at `SYNC_MUTEX_LOCK` only. `THMUON_MUTEX` is ignored (meaning not checked). Waits under 100 us are hidden by default (`--min-us`). Tested on two captures of the author's own stress scenario | Open |
| Analyzer: input | Needs the text from `traceprinter`; it does not read `.kev` files itself | By design |
| Telemetry | Thread `state` is the raw numeric code; the host tool does not map it to names | Open |
| Security | The agent accepts any TCP client on its port and has no authentication. One client at a time; a stale collector steals the connection | NOT hardened; use an isolated link |
| Agent shutdown | `kill` (SIGTERM) does not end an agent that has no client connected: its main thread is blocked in the socket call `accept()` (inferred from state `REPLY` on `io-sock`) and the signal does not interrupt it, so it keeps TCP 9090. With a client connected SIGTERM works. `kill -9` always works ([evidence/sigterm-no-client-qemu.txt](evidence/sigterm-no-client-qemu.txt)). Not fixed, to keep the measured binary unchanged. Check `pidin` before restarting | Open |
| Privileges | `SCHED_FIFO` needs root or the scheduling ability on the guest | By design |
| Transfer | Files move over HTTP because SSH with default credentials was refused on this image | By design |
| Raw traces | `.kev` files are not committed (`scripts/sync.sh` refuses them); decoded excerpts and analyzer reports are | By design |
| Build targets | `make ARCH=aarch64` exists in the Makefile but was never built | NOT MEASURED |
| Resource manager | One frame per `open()`; read with a buffer of 4096 bytes or more or the end of the frame is cut off. It is the agent's only TCP client, so the host collector cannot connect while it runs. Needs root. Run only on the QEMU guest, with the demo script; not load-tested, not hardened. The device is readable by every local process | Open |
| Explanation layer | Rule-based text depends on the analyzer verdicts and on the priorities given with `--prio`; it explains only what the trace shows. In the author's first test (an earlier prompt that asked the model to analyse the facts itself), `nemotron-mini:4b` invented priority numbers and `nemotron-3-nano:4b` named the wrong waiter and swapped waiter and holder; since v2.3 the prompt only asks the model to rewrite the rule-based text, and the outputs of that prompt are in `docs/evidence/explain-local-llm.txt` (not scored; read them before relying on them). `nemotron-3-nano:4b` thinks first and took about 50 s on a GTX 1060 3 GB. The `--ai` option has not been called live by the author (NOT MEASURED); the model's answer is not checked by the tool, and the prompt asks it to use only the supplied facts | Open |
| HTML report | Static file generated from one analyzer JSON; no live view, no charts, first 40 locks only. Checked on the fixtures, not on a full trace | Open |
| Build warning | `qcc` prints `'spin_us' defined but not used` for `agent/src/rt_sentinel_agent.c`. Harmless; not removed, so that the measured binary (md5 5f990abd403f7271c1316d61308194ba) stays unchanged | Open |
| Project process | Repository is private until just before submission; demo video not recorded. Host build, analyzer tests and doc checks were re-run from a clean clone ([evidence](evidence/clean-clone-build.txt)); the guest steps of the codelab were not re-run from the clone | PENDING |
