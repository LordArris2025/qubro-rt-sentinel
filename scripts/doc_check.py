#!/usr/bin/env python3
"""Documentation consistency check for qubro-rt-sentinel (standard library only).

Run from anywhere inside the repository:   python3 scripts/doc_check.py

Checks
  1. required documents exist
  2. relative links in the Markdown files resolve to existing files
  3. no placeholder text or stale status wording
  4. no private strings from .git/sync-block-patterns in any tracked or new text
     file (the strings themselves are never printed)
  5. key numbers agree between README, JUDGES and the evidence files
Exit code 0 = all good, 1 = at least one problem.
"""
import os
import re
import subprocess
import sys

ROOT = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True,
                      text=True, cwd=os.path.dirname(os.path.abspath(__file__))).stdout.strip()
if not ROOT:
    sys.exit("run inside the git repository")
os.chdir(ROOT)

REQUIRED = [
    "README.md", "LICENSE", "JUDGES.md", "CODELAB.md", "CHANGELOG.md", "PRIVACY.md",
    "THIRD_PARTY.md", "docs/ARCHITECTURE.md", "docs/QNX_EVIDENCE.md",
    "docs/KNOWN_LIMITATIONS.md", "docs/PROTOCOL.md", "docs/evidence/TRACE_NOTES.md",
    "bench/RESULTS.md", "bench/REPEATS.md", "docs/evidence/guest-qemu.txt", "docs/evidence/resmgr-qemu.txt",
    "docs/evidence/sigterm-no-client-qemu.txt", "docs/evidence/clean-clone-build.txt", "resmgr/src/sentinel_resmgr.c", "agent/src/rt_sentinel_agent.c", "host/analyzer/trace_analyzer.py",
    "tests/test_trace_analyzer.py", "host/explain/explain_trace.py", "tests/test_explain_trace.py", "host/dashboard/sentinel_dashboard.py", "tests/test_dashboard.py", "docs/evidence/dashboard-replay-v13_nopi.png",
    "docs/evidence/explain-fixtures.txt", "docs/evidence/explain-local-llm.txt", "docs/DEVPOST.md", "docs/evidence/dashboard-sample.html",
]
PLACEHOLDER_RE = re.compile(
    r"\bTODO\b|\bFIXME\b|\bTBD\b|lorem ipsum|<[a-z_ ]*(?:ip|address|name|path|pid|your)[a-z_ ]*>",
    re.IGNORECASE)
STALE_PHRASES = [
    "not yet run on", "not verified on real qnx", "first run as bring-up",
    "(default 1000 us)", "first runs are bring-up",
]
# file -> strings that must appear in it (one source of truth: the evidence files)
CANON = {
    "README.md": ["39.7 us", "27.0 ms", "3.56 ms", "21,191.0 us", "3,031.0 us",
                  "12.3 us", "25,034.9 us", "3,124.8 us", "21,860.2 us", "3,027.6 us"],
    "docs/DEVPOST.md": ["12.3 us", "25,034.9 us", "3,124.8 us", "21,860.2 us", "3,027.6 us"],
    "JUDGES.md": ["39.7 us", "27.0 ms", "21,191.0 us", "3,031.0 us",
                  "12.3 us", "25,034.9 us", "3,124.8 us", "21,860.2 us", "3,027.6 us"],
    "CODELAB.md": ["39.7 us", "27.0 ms", "21,191.0 us", "3,031.0 us",
                   "12.3 us", "25,034.9 us", "3,124.8 us", "21,860.2 us", "3,027.6 us"],
    "docs/evidence/TRACE_NOTES.md": ["21,191.0 us", "3,031.0 us", "21,317.3 us", "3,072.0 us"],
    "bench/RESULTS.md": ["39.7", "27 005", "0.08", "7.2"],
    "bench/REPEATS.md": ["12.3 (min 8.6", "25034.9 (min 22357.6", "3124.8 (min 3064.9",
                         "21860.2 (min 21210.2", "3027.6 (min 3026.0"],
}
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")

problems = []


def bad(msg):
    problems.append(msg)
    print("  [FAIL] " + msg)


def good(msg):
    print("  [ OK ] " + msg)


def md_files():
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                         capture_output=True, text=True).stdout.split("\n")
    return [f for f in out if f]


def read(path):
    with open(path, "r", errors="replace") as f:
        return f.read()


def strip_code(text):
    return re.sub(r"```.*?```", "", text, flags=re.DOTALL)


files = md_files()
mds = [f for f in files if f.endswith(".md") and os.path.exists(f)]

print("== required documents ==")
miss = [f for f in REQUIRED if not os.path.exists(f)]
for f in miss:
    bad("missing: " + f)
if not miss:
    good("%d required files present" % len(REQUIRED))

print("== relative links ==")
n_links = 0
for f in mds:
    base = os.path.dirname(f)
    for target in LINK_RE.findall(strip_code(read(f))):
        if re.match(r"^(https?:|mailto:|#)", target):
            continue
        path = target.split("#")[0]
        if not path:
            continue
        n_links += 1
        if not os.path.exists(os.path.normpath(os.path.join(base, path))):
            bad("%s: broken link -> %s" % (f, target))
if not any("broken link" in p for p in problems):
    good("%d relative links resolve" % n_links)

print("== placeholders and stale wording ==")
check_files = [f for f in files if os.path.exists(f) and
               (f.endswith(".md") or f.endswith(".c") or f.endswith(".py") or f.endswith(".sh"))
               and f != "scripts/doc_check.py"]
before = len(problems)
for f in check_files:
    text = read(f)
    for i, line in enumerate(text.split("\n"), 1):
        if PLACEHOLDER_RE.search(line):
            bad("%s:%d placeholder text" % (f, i))
        low = line.lower()
        for ph in STALE_PHRASES:
            if ph in low and f != "docs/evidence/TRACE_NOTES.md":
                bad("%s:%d stale wording %r" % (f, i, ph))
if len(problems) == before:
    good("none found in %d files" % len(check_files))

print("== private strings (.git/sync-block-patterns) ==")
patfile = os.path.join(subprocess.run(["git", "rev-parse", "--git-dir"], capture_output=True,
                                      text=True).stdout.strip(), "sync-block-patterns")
if os.path.exists(patfile):
    pats = [p.rstrip("\n") for p in open(patfile, errors="replace") if p.strip()]
    hits = 0
    for f in files:
        if not os.path.exists(f) or os.path.isdir(f):
            continue
        try:
            text = read(f)
        except OSError:
            continue
        for n, p in enumerate(pats, 1):
            if p in text:
                bad("pattern #%d from sync-block-patterns found in %s (value not shown)" % (n, f))
                hits += 1
    if not hits:
        good("%d private patterns, none found in %d files" % (len(pats), len(files)))
else:
    print("  [skip] .git/sync-block-patterns not found on this machine")

print("== numbers agree across documents ==")
before = len(problems)
for f, needles in CANON.items():
    if not os.path.exists(f):
        continue
    text = read(f)
    for nd in needles:
        if nd not in text:
            bad("%s does not contain %r" % (f, nd))
if len(problems) == before:
    good("key numbers present in README, JUDGES, CODELAB and the evidence files")

print()
if problems:
    print("%d problem(s) found." % len(problems))
    sys.exit(1)
print("All documentation checks passed.")
