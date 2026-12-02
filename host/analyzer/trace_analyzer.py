#!/usr/bin/env python3
"""Qubro RT-Sentinel trace analyzer.

Reads the text output of the QNX SDP `traceprinter -f FILE.kev`, finds
contended mutex locks, names the lock holder, and says whether a third thread
of the same process ran while the waiter was blocked (priority inversion).

Stdlib only, Python 3.9+.

    python3 trace_analyzer.py /tmp/inv_nopi.txt --prio 2=50 --prio 3=10 --prio 4=30
    python3 trace_analyzer.py /tmp/inv_pi.txt --pid 843805 --json out.json

Honesty rules:
  * Thread priorities are NOT in the trace. They are used only when given with
    --prio (taken from pidin or telemetry). Without them a verdict can be at
    most INVERSION_CANDIDATE.
  * Holder = thread running on the CPU at the first SYNC_MUTEX_UNLOCK of the
    same mutex after the waiter blocked. It is an inference from the trace.
  * THMUON_MUTEX events are ignored (their meaning was not checked).
"""
import argparse
import bisect
import json
import re
import sys
from collections import defaultdict

EVENT_RE = re.compile(
    r"^t:0x(?P<t>[0-9a-fA-F]+)\s+CPU:(?P<cpu>\d+)\s+(?P<cls>[A-Z_0-9]+)\s*:"
    r"(?P<ev>[A-Z_0-9]+)(?:/\d+)?\s*(?P<rest>.*)$"
)
PIDTID_RE = re.compile(r"pid:(\d+)\s+tid:(\d+)")
SYNC_RE = re.compile(r"sync_p:0x([0-9a-fA-F]+)")
CPS_RE = re.compile(r"TRACE_CYCLES_PER_SEC::?\s*(\d+)")

# THREAD events that say nothing certain about whether the thread stopped running.
IGNORED_THREAD_EVENTS = {"THMUON_MUTEX", "THCREATE", "THDESTROY"}

SIGNIFICANT_SHARE = 0.10  # third thread must run >= 10 % of the blocked window

V_INVERSION = "PRIORITY_INVERSION"
V_CANDIDATE = "INVERSION_CANDIDATE"
V_BOUNDED = "BOUNDED_BLOCKING"
V_UNKNOWN = "UNKNOWN_HOLDER"
VERDICTS = (V_INVERSION, V_CANDIDATE, V_BOUNDED, V_UNKNOWN)


def parse_trace(lines):
    """Return (events, cycles_per_sec). events = list of dicts, file order."""
    events = []
    cps = None
    for line in lines:
        if cps is None:
            m = CPS_RE.search(line)
            if m:
                cps = int(m.group(1))
                continue
        if not line.startswith("t:0x"):
            continue
        m = EVENT_RE.match(line.rstrip("\n"))
        if not m:
            continue
        rest = m.group("rest")
        ev = {
            "t": int(m.group("t"), 16),
            "cpu": int(m.group("cpu")),
            "cls": m.group("cls"),
            "ev": m.group("ev"),
            "pid": None,
            "tid": None,
            "sync": None,
        }
        pt = PIDTID_RE.search(rest)
        if pt:
            ev["pid"], ev["tid"] = int(pt.group(1)), int(pt.group(2))
        sp = SYNC_RE.search(rest)
        if sp:
            ev["sync"] = int(sp.group(1), 16)
        rv = re.search(r"ret_val:(-?\d+)", rest)
        if rv:
            ev["ret"] = int(rv.group(1))
        events.append(ev)
    return events, cps


def analyze(events, cps, prio=None, min_us=100.0, pid_filter=None):
    """Analyze time-sorted events. Returns dict with 'locks' and 'summary'."""
    prio = prio or {}
    events = sorted(events, key=lambda e: e["t"])  # stable sort
    if not events:
        return {"locks": [], "summary": _summary([], 0, cps)}
    t_start = events[0]["t"]
    to_us = lambda cyc: cyc * 1e6 / cps

    cur = {}          # cpu -> (pid, tid, t0) currently running
    last_run = {}     # cpu -> (pid, tid) last THRUNNING
    segments = []     # (cpu, t0, t1, pid, tid)
    pending = {}      # cpu -> (t_call, sync) lock call not yet known to block
    waiting = {}      # (pid, tid) -> record, blocked in lock
    awaiting = defaultdict(list)  # sync -> records still without holder
    done = []

    def close(cpu, t):
        run = cur.pop(cpu, None)
        if run and t > run[2]:
            segments.append((cpu, run[2], t, run[0], run[1]))

    for e in events:
        cpu, t, cls, name = e["cpu"], e["t"], e["cls"], e["ev"]
        if cls == "THREAD" and e["pid"] is not None:
            key = (e["pid"], e["tid"])
            if name == "THRUNNING":
                close(cpu, t)
                cur[cpu] = (e["pid"], e["tid"], t)
                last_run[cpu] = key
                w = waiting.get(key)
                if w and w["resume_cpu"] is None:
                    w["resume_cpu"] = cpu
            elif name in IGNORED_THREAD_EVENTS:
                pass
            else:
                # a thread leaving the running state closes its own segment only
                for c, run in list(cur.items()):
                    if (run[0], run[1]) == key:
                        close(c, t)
                if name == "THMUTEX" and cpu in pending:
                    t_call, sync = pending.pop(cpu)
                    rec = {
                        "pid": e["pid"], "tid": e["tid"], "sync": sync,
                        "t_call": t_call, "t_block": t, "cpu_call": cpu,
                        "resume_cpu": None, "holder": None,
                        "holder_source": None, "t_unlock": None,
                        "t_exit": None, "ret": None,
                    }
                    waiting[key] = rec
                    awaiting[sync].append(rec)
        elif cls == "KER_CALL" and name == "SYNC_MUTEX_LOCK":
            pending[cpu] = (t, e["sync"])
        elif cls == "KER_CALL" and name == "SYNC_MUTEX_UNLOCK":
            recs = awaiting.get(e["sync"])
            if recs:
                if cpu in cur:
                    holder, src = (cur[cpu][0], cur[cpu][1]), "running"
                elif cpu in last_run:
                    holder, src = last_run[cpu], "last_running"
                else:
                    holder, src = None, None
                for rec in recs:
                    if rec["t_block"] <= t and rec["holder"] is None:
                        rec["holder"], rec["holder_source"] = holder, src
                        rec["t_unlock"] = t
                        rec["holder_found"] = True
                awaiting[e["sync"]] = [r for r in recs if not r.get("holder_found")]
        elif cls == "KER_EXIT" and name == "SYNC_MUTEX_LOCK":
            pending.pop(cpu, None)
            for key, w in list(waiting.items()):
                if w["resume_cpu"] == cpu:
                    w["t_exit"] = t
                    w["ret"] = e.get("ret")
                    done.append(waiting.pop(key))
                    if w in awaiting.get(w["sync"], []):
                        awaiting[w["sync"]].remove(w)
                    break

    t_end = events[-1]["t"]
    for cpu in list(cur):
        close(cpu, t_end)

    # per-CPU segment index for window sums
    per_cpu = defaultdict(list)
    for seg in segments:
        per_cpu[seg[0]].append(seg)
    index = {}
    for cpu, segs in per_cpu.items():
        segs.sort(key=lambda s: s[1])
        index[cpu] = (segs, [s[2] for s in segs])

    def window_run(t0, t1):
        out = defaultdict(int)
        for segs, ends in index.values():
            i = bisect.bisect_right(ends, t0)
            while i < len(segs) and segs[i][1] < t1:
                _, a, b, pid, tid = segs[i]
                lo, hi = max(a, t0), min(b, t1)
                if hi > lo:
                    out[(pid, tid)] += hi - lo
                i += 1
        return out

    locks = []
    for rec in done:
        blocked_us = to_us(rec["t_exit"] - rec["t_call"])
        if blocked_us < min_us:
            continue
        if pid_filter is not None and rec["pid"] != pid_filter:
            continue
        window = max(rec["t_exit"] - rec["t_block"], 1)
        runs = window_run(rec["t_block"], rec["t_exit"])
        waiter = (rec["pid"], rec["tid"])
        holder = rec["holder"]
        wprio = prio.get(rec["tid"])
        hprio = prio.get(holder[1]) if holder and holder[0] == rec["pid"] else None

        others = []
        for (pid, tid), cyc in sorted(runs.items(), key=lambda kv: -kv[1]):
            if pid != rec["pid"] or (pid, tid) in (waiter, holder):
                continue
            others.append({
                "tid": tid, "run_us": round(to_us(cyc), 1),
                "share": round(cyc / window, 4), "prio": prio.get(tid),
            })

        verdict, reason = _verdict(holder, wprio, hprio, others)
        locks.append({
            "waiter_pid": rec["pid"], "waiter_tid": rec["tid"],
            "mutex": "0x%x" % rec["sync"],
            "t_call_us": round(to_us(rec["t_call"] - t_start), 1),
            "blocked_us": round(blocked_us, 1),
            "holder_tid": holder[1] if holder else None,
            "holder_pid": holder[0] if holder else None,
            "holder_source": rec["holder_source"],
            "holder_run_us": round(to_us(runs.get(holder, 0)), 1) if holder else None,
            "others": others,
            "verdict": verdict, "reason": reason,
            "ret_val": rec["ret"],
        })
    incomplete = len(waiting)
    return {"locks": locks, "summary": _summary(locks, incomplete, cps)}


def _verdict(holder, wprio, hprio, others):
    if holder is None:
        return V_UNKNOWN, "no SYNC_MUTEX_UNLOCK of this mutex found after the waiter blocked"
    significant = [o for o in others if o["share"] >= SIGNIFICANT_SHARE]
    if not significant:
        return V_BOUNDED, "no third thread of the process ran >= 10% of the blocked window"
    unknown = False
    for o in significant:
        p = o["prio"]
        if wprio is None or hprio is None or p is None:
            unknown = True
        elif hprio < p < wprio:
            return V_INVERSION, (
                "tid %d (prio %d, between holder %d and waiter %d) ran %.0f%% of the window"
                % (o["tid"], p, hprio, wprio, o["share"] * 100))
    if unknown:
        return V_CANDIDATE, "a third thread ran >= 10% of the window; priorities not supplied"
    return V_BOUNDED, "third threads ran but none has a priority between holder and waiter"


def _summary(locks, incomplete, cps):
    counts = {v: 0 for v in VERDICTS}
    for lk in locks:
        counts[lk["verdict"]] += 1
    vals = [lk["blocked_us"] for lk in locks]
    return {
        "contended_locks": len(locks),
        "verdicts": counts,
        "mean_blocked_us": round(sum(vals) / len(vals), 1) if vals else None,
        "max_blocked_us": max(vals) if vals else None,
        "incomplete_waits": incomplete,
        "cycles_per_sec": cps,
    }


def format_report(result, max_rows=200):
    out = ["Qubro RT-Sentinel trace analysis", "=" * 32]
    for i, lk in enumerate(result["locks"][:max_rows], 1):
        out.append("")
        out.append("#%d  mutex %s  waiter tid %d (pid %d)  blocked %.1f us  at t=%.1f us"
                   % (i, lk["mutex"], lk["waiter_tid"], lk["waiter_pid"],
                      lk["blocked_us"], lk["t_call_us"]))
        if lk["holder_tid"] is None:
            out.append("    holder: unknown")
        else:
            out.append("    holder: tid %d, ran %.1f us in the window (source: %s)"
                       % (lk["holder_tid"], lk["holder_run_us"], lk["holder_source"]))
        for o in lk["others"]:
            p = "" if o["prio"] is None else " prio %d" % o["prio"]
            out.append("    other:  tid %d%s ran %.1f us (%.0f%% of window)"
                       % (o["tid"], p, o["run_us"], o["share"] * 100))
        out.append("    verdict: %s - %s" % (lk["verdict"], lk["reason"]))
    if len(result["locks"]) > max_rows:
        out.append("")
        out.append("... %d more locks not printed (use --json for all)" % (len(result["locks"]) - max_rows))
    s = result["summary"]
    out += ["", "Summary", "-" * 7,
            "contended locks : %d" % s["contended_locks"]]
    for v in VERDICTS:
        out.append("  %-20s %d" % (v, s["verdicts"][v]))
    if s["contended_locks"]:
        out.append("mean blocked    : %.1f us" % s["mean_blocked_us"])
        out.append("max blocked     : %.1f us" % s["max_blocked_us"])
    out.append("incomplete waits: %d" % s["incomplete_waits"])
    return "\n".join(out)


def _parse_prio(items):
    prio = {}
    for item in items or []:
        try:
            tid, p = item.split("=")
            prio[int(tid)] = int(p)
        except ValueError:
            raise SystemExit("bad --prio %r, expected TID=PRIORITY, for example 2=50" % item)
    return prio


def main(argv=None):
    ap = argparse.ArgumentParser(description="Find contended mutex locks and priority inversion in a traceprinter text file.")
    ap.add_argument("trace", help="text output of: traceprinter -f FILE.kev")
    ap.add_argument("--prio", action="append", metavar="TID=PRIO",
                    help="thread priority (from pidin or telemetry); repeatable; applies to the waiter's process")
    ap.add_argument("--min-us", type=float, default=100.0, help="ignore waits shorter than this (default 100)")
    ap.add_argument("--pid", type=int, help="only report waiters of this pid")
    ap.add_argument("--cps", type=int, help="override TRACE_CYCLES_PER_SEC")
    ap.add_argument("--json", metavar="FILE", help="also write the result as JSON")
    ap.add_argument("--max-rows", type=int, default=200, help="max locks printed in the text report")
    args = ap.parse_args(argv)

    with open(args.trace, "r", errors="replace") as f:
        events, cps = parse_trace(f)
    cps = args.cps or cps
    if not cps:
        raise SystemExit("TRACE_CYCLES_PER_SEC not found in the file; pass --cps N")
    if not events:
        raise SystemExit("no event lines found; is this the output of traceprinter?")
    result = analyze(events, cps, _parse_prio(args.prio), args.min_us, args.pid)
    print(format_report(result, args.max_rows))
    if args.json:
        with open(args.json, "w") as f:
            json.dump(result, f, indent=2)
        print("\nJSON written to %s" % args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
