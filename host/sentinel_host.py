#!/usr/bin/env python3
"""Qubro RT-Sentinel host collector (MVP).

Connects to the QNX agent over TCP, ingests newline-delimited JSON frames and
prints live jitter / response-time stats with a threshold alert.
Stdlib only. Usage:

    python3 sentinel_host.py --host 127.0.0.1 --port 9090 --threshold-us 1000
    python3 sentinel_host.py --log run.jsonl     # also record raw frames
"""
import argparse
import json
import socket
import statistics
import sys
import time
from collections import deque

RED, GREEN, DIM, RST = "\033[31m", "\033[32m", "\033[2m", "\033[0m"


def pct(values, p):
    if not values:
        return 0.0
    s = sorted(values)
    return s[min(len(s) - 1, int(round(p / 100.0 * (len(s) - 1))))]


def frames(sock):
    """Yield decoded JSON frames from a socket, one per line."""
    buf = b""
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            return
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            if not line.strip():
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                print(f"{DIM}skip malformed frame{RST}", file=sys.stderr)


def summarize(maxes, alerts, total):
    if not maxes:
        return
    print("\n--- summary ---")
    print(f"frames={total} alerts={alerts}")
    print(f"per-frame max jitter (us): p50={pct(maxes, 50):.1f} "
          f"p99={pct(maxes, 99):.1f} max={max(maxes):.1f} "
          f"mean={statistics.fmean(maxes):.1f}")


def run(args):
    maxes = deque(maxlen=20000)
    alerts = total = 0
    logf = open(args.log, "a", buffering=1) if args.log else None
    try:
        while True:
            try:
                sock = socket.create_connection((args.host, args.port), timeout=5)
                sock.settimeout(None)
            except OSError as e:
                print(f"{DIM}waiting for agent {args.host}:{args.port} ({e}){RST}")
                time.sleep(1)
                continue
            print(f"connected to {args.host}:{args.port}")
            try:
                for f in frames(sock):
                    total += 1
                    if logf:
                        logf.write(json.dumps(f) + "\n")
                    j, r = f["jitter_us"], f["resp_us"]
                    maxes.append(j["max"])
                    bad = j["max"] > args.threshold_us or r["max"] > args.threshold_us
                    alerts += bad
                    tag = f"{RED}ALERT{RST}" if bad else f"{GREEN}OK   {RST}"
                    print(f"{tag} seq={f['seq']:<6} n={f['n']:<3} "
                          f"jit min/avg/max={j['min']:7.1f}/{j['avg']:7.1f}/{j['max']:8.1f} us  "
                          f"resp avg/max={r['avg']:7.1f}/{r['max']:8.1f} us  "
                          f"missed={f['missed']:<3} "
                          f"{f['sched']['policy']}/{f['sched']['prio']} "
                          f"thr={(f.get('proc') or {}).get('threads', '?')}"
                          f"{' [stress]' if f.get('stress') else ''}"
                          f"{' [PI]' if f.get('pi') else ''}")
            except (OSError, KeyError) as e:
                print(f"link error: {e}", file=sys.stderr)
            finally:
                sock.close()
            print("agent disconnected, retrying...")
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        summarize(list(maxes), alerts, total)
        if logf:
            logf.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9090)
    ap.add_argument("--threshold-us", type=float, default=1000.0,
                    help="alert when jitter or response exceeds this (default 1000; the QEMU "
                         "image has a 1 ms clock tick, so go lower only on hardware you have measured)")
    ap.add_argument("--log", help="append raw JSON frames to this file")
    run(ap.parse_args())


if __name__ == "__main__":
    main()
