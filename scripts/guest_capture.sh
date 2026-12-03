#!/bin/sh
# guest_capture.sh - run on the QNX GUEST (as root). Repeats each scenario and
# records, for every run: telemetry summary (5 s), agent diag lines, kernel trace (3 s).
#
#   sh /tmp/guest_capture.sh [RUNS]        (default 3 runs per scenario)
#
# Scenarios: base = no stress, nopi = --stress-test, pi = --stress-test --pi.
# Output goes to /tmp/cap. Needs /tmp/rt_sentinel_agent, python3, tracelogger.
RUNS=${1:-3}
AGENT=${AGENT:-/tmp/rt_sentinel_agent}
OUT=${OUT:-/tmp/cap}

if pidin | grep -q rt_sentinel_agent; then
    echo "STOP: rt_sentinel_agent is already running. End it first: pidin | grep rt_sentinel, then kill -9 PID"
    exit 1
fi
if [ ! -x "$AGENT" ]; then echo "STOP: $AGENT not found or not executable"; exit 1; fi

rm -rf "$OUT"
mkdir -p "$OUT"

cat > /tmp/guest_collect.py <<'PYEOF'
import json, socket, sys, time
dur = float(sys.argv[1]) if len(sys.argv) > 1 else 5.0
s = None
for _ in range(10):
    try:
        s = socket.create_connection(("127.0.0.1", 9090), timeout=2)
        break
    except OSError:
        time.sleep(0.5)
if s is None:
    print("cannot connect to agent on 127.0.0.1:9090", file=sys.stderr)
    sys.exit(1)
s.settimeout(2)
buf = b""
frames = []
t_end = time.time() + dur
while time.time() < t_end:
    try:
        chunk = s.recv(4096)
    except socket.timeout:
        continue
    if not chunk:
        break
    buf += chunk
    while b"\n" in buf:
        line, buf = buf.split(b"\n", 1)
        if line.strip():
            try:
                frames.append(json.loads(line))
            except ValueError:
                pass
s.close()
if not frames:
    print("no frames received", file=sys.stderr)
    sys.exit(1)
pr = {}
for f in frames:
    for t in f.get("threads", []):
        lo, hi = pr.get(t["tid"], (t["prio"], t["prio"]))
        pr[t["tid"]] = (min(lo, t["prio"]), max(hi, t["prio"]))
rmax = [f["resp_us"]["max"] for f in frames]
n = sum(f["n"] for f in frames)
miss = sum(f["missed"] for f in frames)
out = {
    "frames": len(frames),
    "pid": (frames[-1].get("proc") or {}).get("pid"),
    "stress": frames[-1].get("stress"),
    "pi": frames[-1].get("pi"),
    "resp_max_us": max(rmax),
    "resp_frame_max_mean_us": sum(rmax) / len(rmax),
    "jitter_max_us": max(f["jitter_us"]["max"] for f in frames),
    "missed_total": miss,
    "missed_per_frame": miss / len(frames),
    "periods": n,
    "prio_range": {str(k): list(v) for k, v in sorted(pr.items())},
}
print(json.dumps(out))
PYEOF

{ echo '$ uname -a'; uname -a; } > "$OUT/guest_evidence.txt" 2>&1

for mode in base nopi pi; do
    case $mode in
        base) ARGS="" ;;
        nopi) ARGS="--stress-test" ;;
        pi)   ARGS="--stress-test --pi" ;;
    esac
    i=1
    while [ $i -le $RUNS ]; do
        TAG=${mode}_$i
        echo "== run $TAG =="
        $AGENT $ARGS > "$OUT/agent_$TAG.log" 2>&1 &
        PID=$!
        sleep 2
        python3 /tmp/guest_collect.py 5 > "$OUT/telemetry_$TAG.json" 2> "$OUT/collect_$TAG.err"
        if [ "$mode" != base ]; then
            if [ $i -eq 1 ]; then
                { echo "\$ pidin | grep rt_sentinel_agent   ($TAG)"; pidin | grep rt_sentinel_agent; } >> "$OUT/guest_evidence.txt" 2>&1
            fi
            tracelogger -s 3 -f "$OUT/inv_$TAG.kev" > "$OUT/tracelogger_$TAG.log" 2>&1
        fi
        echo "$TAG $PID" >> "$OUT/pids.txt"
        kill -9 $PID
        sleep 1
        i=$((i+1))
    done
done
echo "done. Files are in $OUT:"
ls -l "$OUT"
