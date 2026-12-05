# Third-party software and licenses

| Component | Use | License | Notes |
|---|---|---|---|
| QNX Software Development Platform 8.0 | Toolchain (`qcc`), headers, `mkqnximage`, `traceprinter`, target OS image with `tracelogger` and `pidin` | QNX SDP 8.0 Non-Commercial license (QNX Everywhere) | Not redistributed in this repository. Install it yourself from QNX Everywhere. |
| QEMU | Runs the QNX guest | GPL-2.0 | Used as a tool, not redistributed. |
| Python standard library | Host collector, analyzer, tests, `scripts/doc_check.py` | PSF License | No third-party Python packages are required. |
| Mermaid (rendered by the Git hosting site) | Diagrams in `docs/` | MIT | Diagram text only; nothing is bundled. |

All source code in this repository is original work under the MIT license (see [LICENSE](LICENSE)). QNX is a trademark of BlackBerry Limited. This is an independent community project, not affiliated with or endorsed by BlackBerry or QNX. No QNX logos or marks are used as branding.

## AI assistance disclosure

Claude (Anthropic) was used as a coding and documentation assistant during development: drafting code and documents, and building the trace analyzer and its tests. The author ran all builds, QEMU sessions, measurements and kernel traces, and the numbers in this repository come from those runs. No AI model is called by the project's code at run time unless the user passes `--remote` to `host/explain/explain_trace.py`, which then sends a numbers-only summary to the Meta Model API (Muse Spark 1.3) using the user's own key (environment variable).
