import json, os, socket, sys, tempfile, threading, time, unittest, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "host", "dashboard"))
import sentinel_dashboard as sd


def frame(seq, resp=10.0, jit=5.0, prios=(40, 50, 10, 30), stress=False, pi=False):
    return {"v": 1, "seq": seq, "n": 25, "missed": 0, "stress": stress, "pi": pi,
            "jitter_us": {"min": 0.4, "avg": 2.0, "max": jit}, "resp_us": {"avg": 3.0, "max": resp},
            "sched": {"policy": "FIFO", "prio": 50},
            "threads": [{"tid": i + 1, "prio": p, "policy": "FIFO", "state": 6} for i, p in enumerate(prios)]}


def serve(state):
    srv = sd.make_server(state, "127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


class T(unittest.TestCase):
    def test_summarize_alert_threshold(self):
        self.assertFalse(sd.summarize(frame(1, resp=999.0), 1000.0)["alert"])
        self.assertTrue(sd.summarize(frame(1, resp=1000.1), 1000.0)["alert"])
        self.assertTrue(sd.summarize(frame(1, jit=5000.0), 1000.0)["alert"])

    def test_summarize_rejects_bad_frames(self):
        for bad in (None, 5, {}, {"resp_us": {}, "jitter_us": {}}, {"resp_us": {"max": "x"}, "jitter_us": {"max": 1}}):
            with self.assertRaises(ValueError):
                sd.summarize(bad, 1000.0)

    def test_summarize_threads_and_flags(self):
        s = sd.summarize(frame(3, stress=True, pi=True), 1000.0)
        self.assertTrue(s["stress"] and s["pi"])
        self.assertEqual([t["prio"] for t in s["threads"]], [40, 50, 10, 30])

    def test_history_is_bounded(self):
        st = sd.State(1000.0)
        for i in range(sd.HISTORY + 50):
            st.push(frame(i))
        snap = st.snapshot()
        self.assertEqual(len(snap["frames"]), sd.HISTORY)
        self.assertEqual(snap["frames"][-1]["seq"], sd.HISTORY + 49)

    def test_replay_skips_bad_lines_and_serves_state(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "r.jsonl")
            with open(p, "w") as f:
                f.write("not json\n")
                for i in range(5):
                    f.write(json.dumps(frame(i, resp=50.0 if i < 3 else 22000.0)) + "\n")
                f.write('{"seq": 99}\n')
            st = sd.State(1000.0)
            stop = threading.Event()
            threading.Thread(target=sd.replay_source, args=(st, p, 1000.0, False, stop), daemon=True).start()
            srv, port = serve(st)
            try:
                for _ in range(100):
                    if len(st.snapshot()["frames"]) == 5:
                        break
                    time.sleep(0.02)
                snap = json.load(urllib.request.urlopen("http://127.0.0.1:%d/api/state" % port, timeout=3))
                self.assertEqual([f["seq"] for f in snap["frames"]], [0, 1, 2, 3, 4])
                self.assertEqual([f["alert"] for f in snap["frames"]], [False, False, False, True, True])
                page = urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=3).read().decode()
                self.assertIn("<canvas", page)
                self.assertNotIn("http://", page.replace("http://127.0.0.1", ""))   # nothing loaded from the network
            finally:
                stop.set(); srv.shutdown(); srv.server_close()

    def test_sse_delivers_a_pushed_frame(self):
        st = sd.State(1000.0)
        srv, port = serve(st)
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=3)
            s.sendall(b"GET /events HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
            buf = b""
            while b": connected" not in buf:
                buf += s.recv(1024)
            st.push(frame(7, resp=1234.0))
            while b"data:" not in buf:
                buf += s.recv(1024)
            line = [l for l in buf.decode().split("\n") if l.startswith("data:")][0]
            self.assertEqual(json.loads(line[5:])["seq"], 7)
            s.close()
        finally:
            srv.shutdown(); srv.server_close()

    def test_foreign_host_header_is_refused(self):
        st = sd.State(1000.0)
        srv, port = serve(st)
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=3)
            s.sendall(b"GET /api/state HTTP/1.1\r\nHost: evil.example\r\n\r\n")
            self.assertIn(b"403", s.recv(200))
            s.close()
        finally:
            srv.shutdown(); srv.server_close()

    def test_live_source_reads_frames_from_a_tcp_agent(self):
        lsock = socket.socket(); lsock.bind(("127.0.0.1", 0)); lsock.listen(1)
        aport = lsock.getsockname()[1]
        def agent():
            c, _ = lsock.accept()
            for i in range(3):
                c.sendall((json.dumps(frame(i)) + "\n").encode())
                time.sleep(0.02)
            c.sendall(b"garbage\n")
            c.sendall((json.dumps(frame(3)) + "\n").encode())
            time.sleep(0.3); c.close()
        threading.Thread(target=agent, daemon=True).start()
        st = sd.State(1000.0); stop = threading.Event()
        threading.Thread(target=sd.live_source, args=(st, "127.0.0.1", aport, stop), daemon=True).start()
        try:
            for _ in range(100):
                if len(st.snapshot()["frames"]) >= 4:
                    break
                time.sleep(0.03)
            self.assertEqual([f["seq"] for f in st.snapshot()["frames"]][:4], [0, 1, 2, 3])
        finally:
            stop.set(); lsock.close()

    def test_report_loading(self):
        rep = {"locks": [{"blocked_us": 1.0}], "summary": {"contended_locks": 1, "verdicts": {"PRIORITY_INVERSION": 1, "INVERSION_CANDIDATE": 0, "BOUNDED_BLOCKING": 0, "UNKNOWN_HOLDER": 0}, "mean_blocked_us": 1.0, "max_blocked_us": 1.0, "incomplete_waits": 0}}
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "r.json"); json.dump(rep, open(p, "w"))
            r = sd.load_report(p)
            self.assertEqual(r["summary"]["contended_locks"], 1)
            json.dump({"x": 1}, open(p, "w"))
            with self.assertRaises(ValueError):
                sd.load_report(p)


if __name__ == "__main__":
    unittest.main()
