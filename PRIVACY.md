# Privacy and data handling

- The agent reports only timing and scheduling data about its own process: jitter, response time, thread priorities and thread states, and the process id and thread count. It does not read user files or other processes.
- The host collector stores data only if you pass `--log FILE`; the file stays on your machine.
- The trace analyzer works offline on a text file you give it. It makes no network connection.
- Kernel traces (`.kev`) can contain the process ids and thread ids of every process on the guest. Raw `.kev` files are not committed to this repository; only decoded excerpts filtered to the agent process are.
- The agent accepts any TCP client on its port (default 9090) and has no authentication. NOT hardened: run it only on a trusted or isolated network such as the QEMU host-to-guest link.
- `/dev/sentinel` (resource manager) is readable by every process on the guest (mode 0444): any local process can read the timing frame.
- No accounts, analytics, tracking or advertising.
- No AI service is called by default. Only `host/explain/explain_trace.py --remote` calls one (the Meta Model API, `api.meta.ai`; Meta's own data-use terms apply to what is sent and the author has not audited them; the default model id is `muse-spark-1.3`, not the `-contributor` id that allows training on prompts). It sends: counts of lock verdicts, mean and longest wait, and for the longest wait the thread numbers, run time, verdict text and the priorities and run shares of the other threads. It does not send the trace file, process ids, mutex addresses or file paths. The key is read from the environment variable `META_API_KEY`; it is never written to a file or to the repository. Without `--remote` the explanation is produced offline.
- `--local` sends the same numbers-only summary, but to a model server on this computer (default `http://localhost:11434`, Ollama). The tool refuses an address that is not localhost, 127.0.0.1 or ::1. No key is needed.
- The live dashboard (`host/dashboard/sentinel_dashboard.py`) listens on 127.0.0.1 only unless `--bind` says otherwise, refuses requests whose Host header is not local, has no authentication, and loads nothing from the network.
- The HTML report from `--html` is a local file with no external resources (no scripts, fonts or images loaded from the network).
- No license keys, credentials or personal data are stored in this repository.
