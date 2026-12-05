#!/usr/bin/env python3
"""Qubro RT-Sentinel live dashboard (standard library only).

Reads telemetry frames from the QNX agent (TCP, one JSON object per line, protocol version 1) or from a
recorded .jsonl file, and serves one web page on this computer with a real-time chart of the sampler
response and jitter (log scale), a green/red status badge, the thread priorities and, if given, the
report of trace_analyzer.py with the explanation text.

    python3 host/dashboard/sentinel_dashboard.py --host 172.31.1.11            # live, open http://127.0.0.1:8080
    python3 host/dashboard/sentinel_dashboard.py --replay bench/runs/v13_nopi.jsonl --loop
    python3 host/dashboard/sentinel_dashboard.py --host 172.31.1.11 --report /tmp/r_nopi.json

The page loads nothing from the network. The server listens on 127.0.0.1 only unless --bind says otherwise.
"""
import argparse
import collections
import importlib.util
import json
import os
import queue
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

HISTORY = 600


def summarize(frame, threshold_us):
    """Reduce one protocol-v1 frame to what the page needs. Raises ValueError for anything else."""
    if not isinstance(frame, dict) or not isinstance(frame.get("resp_us"), dict) or not isinstance(frame.get("jitter_us"), dict):
        raise ValueError("not a telemetry frame")
    try:
        resp_max = float(frame["resp_us"]["max"])
        resp_avg = float(frame["resp_us"].get("avg", 0.0))
        jit_max = float(frame["jitter_us"]["max"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("frame has no usable resp_us / jitter_us")
    threads = []
    for t in (frame.get("threads") or [])[:16]:
        if isinstance(t, dict) and "tid" in t and "prio" in t:
            threads.append({"tid": t["tid"], "prio": t["prio"]})
    sched = frame.get("sched") if isinstance(frame.get("sched"), dict) else {}
    return {
        "seq": frame.get("seq"), "resp_max": resp_max, "resp_avg": resp_avg, "jit_max": jit_max,
        "missed": frame.get("missed", 0), "n": frame.get("n", 0),
        "stress": bool(frame.get("stress")), "pi": bool(frame.get("pi")),
        "prio": sched.get("prio"), "threads": threads,
        "alert": resp_max > threshold_us or jit_max > threshold_us,
    }


class State:
    def __init__(self, threshold_us, report=None):
        self.threshold = threshold_us
        self.report = report
        self.link = "waiting"
        self.frames = collections.deque(maxlen=HISTORY)
        self.subs = []
        self.lock = threading.Lock()

    def push(self, frame):
        s = summarize(frame, self.threshold)
        data = ("data: %s\n\n" % json.dumps(s)).encode()
        with self.lock:
            self.frames.append(s)
            self._fan(data)
        return s

    def set_link(self, link):
        with self.lock:
            self.link = link
            self._fan(("event: link\ndata: %s\n\n" % json.dumps({"link": link})).encode())

    def _fan(self, data):
        for q in list(self.subs):
            try:
                q.put_nowait(data)
            except queue.Full:
                pass  # a stalled browser tab must not block the source

    def subscribe(self):
        q = queue.Queue(maxsize=500)
        with self.lock:
            self.subs.append(q)
        return q

    def unsubscribe(self, q):
        with self.lock:
            if q in self.subs:
                self.subs.remove(q)

    def snapshot(self):
        with self.lock:
            return {"link": self.link, "threshold": self.threshold, "frames": list(self.frames), "report": self.report}


def load_report(path):
    """Analyzer JSON plus the rule-based explanation text (host/explain/explain_trace.py), if importable."""
    with open(path) as f:
        data = json.load(f)
    if "locks" not in data or "summary" not in data:
        raise ValueError("not an analyzer JSON file (needs 'locks' and 'summary')")
    text = None
    mod_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "explain", "explain_trace.py")
    try:
        spec = importlib.util.spec_from_file_location("explain_trace", mod_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        text = mod.rule_based(data)
    except Exception:
        text = None
    return {"summary": data["summary"], "locks": data["locks"][:10], "explanation": text}


def live_source(state, host, port, stop):
    while not stop.is_set():
        try:
            sock = socket.create_connection((host, port), timeout=5)
        except OSError:
            state.set_link("waiting")
            stop.wait(1)
            continue
        sock.settimeout(1.0)
        state.set_link("live")
        buf = b""
        try:
            while not stop.is_set():
                try:
                    chunk = sock.recv(4096)
                except socket.timeout:
                    continue
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    try:
                        state.push(json.loads(line))
                    except ValueError:
                        pass  # bad line: skip it, keep the link
        except OSError:
            pass
        finally:
            sock.close()
        state.set_link("waiting")
        stop.wait(1)


def replay_source(state, path, speed, loop, stop):
    frames = []
    with open(path) as f:
        for line in f:
            try:
                s = json.loads(line)
                summarize(s, state.threshold)
                frames.append(s)
            except ValueError:
                continue
    if not frames:
        print("replay: no usable frames in %s" % path, file=sys.stderr)
        return
    state.set_link("replay")
    delay = 0.05 / max(speed, 0.01)
    while not stop.is_set():
        for fr in frames:
            if stop.is_set():
                return
            state.push(fr)
            stop.wait(delay)
        if not loop:
            state.set_link("replay finished")
            return


def make_handler(state, allowed_hosts):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _send(self, code, ctype, body):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
            if host not in allowed_hosts:   # blocks DNS-rebinding style requests
                return self._send(403, "text/plain", b"forbidden host")
            path = urlparse(self.path).path
            if path == "/":
                return self._send(200, "text/html; charset=utf-8", PAGE.encode())
            if path == "/api/state":
                return self._send(200, "application/json", json.dumps(state.snapshot()).encode())
            if path == "/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                q = state.subscribe()
                try:
                    self.wfile.write(b": connected\n\n")
                    self.wfile.flush()
                    while True:
                        try:
                            item = q.get(timeout=15)
                        except queue.Empty:
                            item = b": ping\n\n"
                        self.wfile.write(item)
                        self.wfile.flush()
                except OSError:
                    pass
                finally:
                    state.unsubscribe(q)
                self.close_connection = True
                return
            self._send(404, "text/plain", b"not found")
    return H


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_server(state, bind, port):
    allowed = {"127.0.0.1", "localhost", "::1", bind}
    return Server((bind, port), make_handler(state, allowed))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", default="127.0.0.1", help="agent address (live mode)")
    ap.add_argument("--port", type=int, default=9090, help="agent TCP port")
    ap.add_argument("--replay", metavar="FILE", help="play a recorded .jsonl file instead of connecting")
    ap.add_argument("--speed", type=float, default=1.0, help="replay speed factor (1 = real time, 50 ms per frame)")
    ap.add_argument("--loop", action="store_true", help="repeat the replay")
    ap.add_argument("--threshold-us", type=float, default=1000.0, help="alert threshold, same default as sentinel_host.py")
    ap.add_argument("--report", metavar="JSON", help="analyzer --json file to show next to the chart")
    ap.add_argument("--http-port", type=int, default=8080)
    ap.add_argument("--bind", default="127.0.0.1", help="listen address (default: this computer only)")
    a = ap.parse_args(argv)
    report = None
    if a.report:
        try:
            report = load_report(a.report)
        except (OSError, ValueError) as ex:
            print("error: %s" % ex, file=sys.stderr)
            return 2
    state = State(a.threshold_us, report)
    stop = threading.Event()
    if a.replay:
        if not os.path.exists(a.replay):
            print("error: %s not found" % a.replay, file=sys.stderr)
            return 2
        target = (replay_source, (state, a.replay, a.speed, a.loop, stop))
    else:
        target = (live_source, (state, a.host, a.port, stop))
    threading.Thread(target=target[0], args=target[1], daemon=True).start()
    srv = make_server(state, a.bind, a.http_port)
    print("dashboard: http://%s:%d  (%s)  Ctrl+C to stop" % (a.bind, srv.server_address[1],
          "replay " + a.replay if a.replay else "live agent %s:%d" % (a.host, a.port)))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        srv.server_close()
    return 0


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Qubro RT-Sentinel dashboard</title><style>
:root{--bg:#f6f8fb;--card:#fff;--ink:#1b2330;--mute:#5d6878;--line:#d9e0ea;--ok:#1a8f5a;--bad:#d6403a;--resp:#d6403a;--jit:#2f6fd0;--warn:#b8860b}
@media (prefers-color-scheme:dark){:root{--bg:#0f1b2d;--card:#16263d;--ink:#eaf0f8;--mute:#9fb0c6;--line:#2a3d58;--ok:#3ccf91;--bad:#ff7a72;--resp:#ff7a72;--jit:#6aa6ff;--warn:#e6b84a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 system-ui,Segoe UI,Calibri,Arial,sans-serif}
main{max-width:1180px;margin:0 auto;padding:16px}
header{display:flex;flex-wrap:wrap;gap:10px 16px;align-items:center;margin-bottom:12px}
h1{font-size:22px;margin:0;flex:1 1 auto}h2{font-size:15px;margin:0 0 8px;color:var(--mute);font-weight:600}
.chip{padding:3px 10px;border:1px solid var(--line);border-radius:999px;font-size:13px;color:var(--mute);background:var(--card)}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));margin-bottom:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.big{font-size:26px;font-weight:700;font-variant-numeric:tabular-nums}.sub{font-size:12px;color:var(--mute)}
#badge{font-size:26px;font-weight:800}#badge.ok{color:var(--ok)}#badge.bad{color:var(--bad)}
.cols{display:grid;gap:12px;grid-template-columns:2fr 1fr}@media (max-width:820px){.cols{grid-template-columns:1fr}}
canvas{width:100%;height:320px;display:block}
.leg{display:flex;gap:16px;font-size:13px;color:var(--mute);margin-top:6px;flex-wrap:wrap}.leg i{display:inline-block;width:18px;height:3px;vertical-align:middle;margin-right:6px}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;padding:4px 6px;border-bottom:1px solid var(--line)}
td.n{font-variant-numeric:tabular-nums}.boost{color:var(--warn);font-weight:600}
pre{white-space:pre-wrap;margin:0;font:13px/1.45 ui-monospace,Consolas,monospace}
</style></head><body><main>
<header><h1>Qubro RT-Sentinel</h1><span class="chip" id="link">link: starting</span><span class="chip" id="mode">-</span></header>
<div class="grid">
 <div class="card"><h2>Status</h2><div id="badge" class="ok">-</div><div class="sub" id="badgesub">no frames yet</div></div>
 <div class="card"><h2>Worst response (last 1 s)</h2><div class="big" id="resp">-</div><div class="sub">sampler, microseconds</div></div>
 <div class="card"><h2>Worst jitter (last 1 s)</h2><div class="big" id="jit">-</div><div class="sub">microseconds</div></div>
 <div class="card"><h2>Missed periods</h2><div class="big" id="missed">-</div><div class="sub">in the last second</div></div>
 <div class="card"><h2>Alerts in view</h2><div class="big" id="alerts">-</div><div class="sub" id="alertsub">frames above threshold</div></div>
</div>
<div class="cols"><div class="card"><h2>Response and jitter, logarithmic scale</h2><canvas id="cv" aria-label="Line chart of worst response and worst jitter per frame"></canvas>
<div class="leg"><span><i style="background:var(--resp)"></i>worst response</span><span><i style="background:var(--jit)"></i>worst jitter</span><span id="thr"></span></div></div>
<div class="card"><h2>Threads of the agent</h2><table><thead><tr><th>tid</th><th>priority now</th><th>seen</th></tr></thead><tbody id="thr_rows"></tbody></table>
<div class="sub" id="thr_note" style="margin-top:6px"></div></div></div>
<div class="card" style="margin-top:12px"><h2>Trace analysis</h2><div id="report" class="sub">No analyzer report loaded. Start the dashboard with --report result.json.</div></div>
</main>@OPEN_SCRIPT@
const S={frames:[],th:1000,prio:{},report:null};
const $=id=>document.getElementById(id);
const fmt=v=>v>=1000?(v/1000).toFixed(v>=10000?1:2)+" ms":v.toFixed(1)+" us";
function css(n){return getComputedStyle(document.documentElement).getPropertyValue(n).trim()}
function track(f){for(const t of f.threads){const p=S.prio[t.tid]||(S.prio[t.tid]={lo:t.prio,hi:t.prio,now:t.prio});p.lo=Math.min(p.lo,t.prio);p.hi=Math.max(p.hi,t.prio);p.now=t.prio}}
function setLink(l){$("link").textContent="link: "+l}
function add(f){S.frames.push(f);if(S.frames.length>300)S.frames.shift();track(f);schedule()}
let pend=false;function schedule(){if(!pend){pend=true;requestAnimationFrame(()=>{pend=false;render()})}}
function render(){const F=S.frames;if(!F.length)return;const f=F[F.length-1];
 const W=F.slice(-20),al=W.some(x=>x.alert),rm=Math.max(...W.map(x=>x.resp_max)),jm=Math.max(...W.map(x=>x.jit_max)),ms=W.reduce((a,x)=>a+(x.missed||0),0);
 const b=$("badge");b.textContent=al?"ALERT":"OK";b.className=al?"bad":"ok";
 $("badgesub").textContent="threshold "+fmt(S.th)+(al?" exceeded in the last second":" not exceeded in the last second");
 $("resp").textContent=fmt(rm);$("jit").textContent=fmt(jm);$("missed").textContent=ms;
 const a=F.filter(x=>x.alert).length;$("alerts").textContent=a;$("alertsub").textContent="of "+F.length+" frames in view";
 $("mode").textContent=(f.stress?"stress test":"no stress")+(f.stress?(f.pi?", priority inheritance ON":", priority inheritance OFF"):"");
 const rows=Object.keys(S.prio).sort((x,y)=>x-y).map(t=>{const p=S.prio[t];const r=p.lo===p.hi?p.lo:p.lo+" to "+p.hi;
  return "<tr><td class='n'>"+t+"</td><td class='n'>"+p.now+"</td><td class='n"+(p.lo!==p.hi?" boost":"")+"'>"+r+(p.lo!==p.hi?" (boosted)":"")+"</td></tr>"}).join("");
 $("thr_rows").innerHTML=rows;$("thr_note").textContent="A priority range such as 10 to 50 means the thread was raised, which is what priority inheritance does to the lock holder.";
 $("thr").textContent="dashed line: alert threshold "+fmt(S.th);draw()}
function draw(){const c=$("cv"),dpr=window.devicePixelRatio||1,w=c.clientWidth,h=c.clientHeight;c.width=w*dpr;c.height=h*dpr;
 const g=c.getContext("2d");g.setTransform(dpr,0,0,dpr,0,0);g.clearRect(0,0,w,h);
 const L=58,R=10,T=8,B=22,pw=w-L-R,ph=h-T-B,lo=0,hi=5;const F=S.frames,N=300;
 const X=i=>L+pw*(i+(N-F.length))/(N-1),Y=v=>T+ph*(1-(Math.log10(Math.max(v,1))-lo)/(hi-lo));
 g.font="12px system-ui,sans-serif";g.fillStyle=css("--mute");g.strokeStyle=css("--line");g.lineWidth=1;
 [[1,"1 us"],[10,"10 us"],[100,"100 us"],[1000,"1 ms"],[10000,"10 ms"],[100000,"100 ms"]].forEach(([v,t])=>{const y=Y(v);g.beginPath();g.moveTo(L,y);g.lineTo(w-R,y);g.stroke();g.textAlign="right";g.textBaseline="middle";g.fillText(t,L-6,y)});
 g.textAlign="center";g.textBaseline="top";g.fillText("last "+(F.length*0.05).toFixed(0)+" s (50 ms per frame)",L+pw/2,h-B+6);
 g.setLineDash([6,4]);g.strokeStyle=css("--warn");g.beginPath();g.moveTo(L,Y(S.th));g.lineTo(w-R,Y(S.th));g.stroke();g.setLineDash([]);
 const line=(key,col)=>{g.strokeStyle=col;g.lineWidth=2;g.beginPath();F.forEach((f,i)=>{const x=X(i),y=Y(f[key]);i?g.lineTo(x,y):g.moveTo(x,y)});g.stroke()};
 line("jit_max",css("--jit"));line("resp_max",css("--resp"));
 g.fillStyle=css("--resp");F.forEach((f,i)=>{if(f.resp_max>S.th){g.beginPath();g.arc(X(i),Y(f.resp_max),2.5,0,6.3);g.fill()}})}
function esc(s){return String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]))}
function showReport(r){if(!r)return;const v=r.summary.verdicts,e=$("report");
 e.className="";e.innerHTML="<div class='grid'><div class='card'><div class='big'>"+r.summary.contended_locks+"</div><div class='sub'>contended locks</div></div>"+
 "<div class='card'><div class='big' style='color:"+css("--bad")+"'>"+v.PRIORITY_INVERSION+"</div><div class='sub'>PRIORITY_INVERSION</div></div>"+
 "<div class='card'><div class='big' style='color:"+css("--ok")+"'>"+v.BOUNDED_BLOCKING+"</div><div class='sub'>BOUNDED_BLOCKING</div></div>"+
 "<div class='card'><div class='big'>"+(r.summary.mean_blocked_us==null?"-":fmt(r.summary.mean_blocked_us))+"</div><div class='sub'>mean wait of a blocked lock</div></div></div>"+
 (r.explanation?"<pre>"+esc(r.explanation)+"</pre>":"")}
async function init(){const s=await (await fetch("/api/state")).json();S.th=s.threshold;setLink(s.link);s.frames.forEach(f=>{S.frames.push(f);track(f)});S.frames=S.frames.slice(-300);showReport(s.report);render();
 const es=new EventSource("/events");es.onmessage=e=>add(JSON.parse(e.data));es.addEventListener("link",e=>setLink(JSON.parse(e.data).link));es.onerror=()=>setLink("dashboard server not reachable")}
window.addEventListener("resize",schedule);init();
</script></body></html>"""

PAGE = PAGE.replace("@OPEN_SCRIPT@", "<" + "script>")


if __name__ == "__main__":
    sys.exit(main())
