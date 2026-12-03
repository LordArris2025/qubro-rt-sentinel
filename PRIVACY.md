# Privacy and data handling

- The agent reports only timing and scheduling data about its own process: jitter, response time, thread priorities and thread states, and the process id and thread count. It does not read user files or other processes.
- The host collector stores data only if you pass `--log FILE`; the file stays on your machine.
- The trace analyzer works offline on a text file you give it. It makes no network connection.
- Kernel traces (`.kev`) can contain the process ids and thread ids of every process on the guest. Raw `.kev` files are not committed to this repository; only decoded excerpts filtered to the agent process are.
- The agent accepts any TCP client on its port (default 9090) and has no authentication. NOT hardened: run it only on a trusted or isolated network such as the QEMU host-to-guest link.
- `/dev/sentinel` (resource manager) is readable by every process on the guest (mode 0444): any local process can read the timing frame.
- No accounts, analytics, tracking or advertising.
- No AI service is called by any code in this repository. If an AI explanation layer is added later, this file will be updated in the same commit, and keys will be read from environment variables, never stored in the repository.
- No license keys, credentials or personal data are stored in this repository.
