# Known limitations

Kept honest on purpose. Update this file in the same commit as the change it describes.

| Area | Limitation | Status |
|---|---|---|
| Platform | All numbers come from one QNX 8.0 Quick Start image under QEMU/KVM. They are not hardware numbers; absolute values depend on the host | By design; hardware NOT MEASURED |
| Repeatability | One run per scenario in [../bench/RESULTS.md](../bench/RESULTS.md); one 3 s trace per scenario. No confidence intervals | PENDING (repeat at least 3 times) |
| Baseline | Recorded with agent v1.1 (sampler code unchanged in v1.2, not re-recorded); one 84.7 ms outlier, probably QEMU host scheduling | PENDING (re-record) |
| Clock tick | The guest tick is 1 ms ([evidence/tickprobe-qemu.txt](evidence/tickprobe-qemu.txt)); timing below about 1 ms is quantised, so the default period is 2 ms | By design on this image |
| Priority inheritance | With `--pi` the response is about 3 ms, not baseline: the sampler still waits for the 3 ms critical section. PI removes the unbounded part only, so the host tool still alerts at its 1000 us threshold | By design |
| Analyzer: priorities | Priorities are not in the trace; the analyzer uses only what `--prio` supplies. Without it the best verdict is `INVERSION_CANDIDATE` | By design |
| Analyzer: holder | The holder is inferred from the thread running on the CPU at the matching unlock; `KER_CALL` lines carry no thread id | By design |
| Analyzer: scope | Looks at `SYNC_MUTEX_LOCK` only. `THMUON_MUTEX` is ignored (meaning not checked). Waits under 100 us are hidden by default (`--min-us`). Tested on two captures of the author's own stress scenario | Open |
| Analyzer: input | Needs the text from `traceprinter`; it does not read `.kev` files itself | By design |
| Telemetry | Thread `state` is the raw numeric code; the host tool does not map it to names | Open |
| Security | The agent accepts any TCP client on its port and has no authentication. One client at a time; a stale collector steals the connection | NOT hardened; use an isolated link |
| Agent shutdown | After `kill` (SIGTERM) the process stayed alive in one test and still held TCP 9090; `kill -9` ended it. Cause not investigated. Check `pidin` before restarting | Open |
| Privileges | `SCHED_FIFO` needs root or the scheduling ability on the guest | By design |
| Transfer | Files move over HTTP because SSH with default credentials was refused on this image | By design |
| Raw traces | `.kev` files are not committed (`scripts/sync.sh` refuses them); decoded excerpts and analyzer reports are | By design |
| Build targets | `make ARCH=aarch64` exists in the Makefile but was never built | NOT MEASURED |
| Not implemented | Resource manager `/dev/sentinel`, dashboard, AI explanation | PENDING |
| Project process | Repository is private until just before submission; demo video not recorded; codelab not yet re-run from a clean clone | PENDING |
