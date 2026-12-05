import io, json, os, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "host", "explain"))
sys.path.insert(0, os.path.join(HERE, "..", "host", "analyzer"))
import explain_trace as ex
import trace_analyzer as ta



def sample(verdict="PRIORITY_INVERSION"):
    lock = {"waiter_pid": 7, "waiter_tid": 2, "mutex": "0x1", "t_call_us": 1.0, "blocked_us": 21069.8,
            "holder_tid": 3, "holder_pid": 7, "holder_source": "running", "holder_run_us": 3007.0,
            "others": [{"tid": 4, "run_us": 17927.2, "share": 0.85, "prio": 30}],
            "verdict": verdict, "reason": "tid 4 ran 85% of the window", "ret_val": 0}
    v = {"PRIORITY_INVERSION": 0, "INVERSION_CANDIDATE": 0, "BOUNDED_BLOCKING": 0, "UNKNOWN_HOLDER": 0}
    v[verdict] = 1
    return {"locks": [lock], "summary": {"contended_locks": 1, "verdicts": v, "mean_blocked_us": 21069.8,
            "max_blocked_us": 21069.8, "incomplete_waits": 0, "cycles_per_sec": 3000000000}}


class T(unittest.TestCase):
    def test_inversion_text_mentions_fix_and_numbers(self):
        t = ex.rule_based(sample())
        self.assertIn("PRIORITY_INVERSION", t)
        self.assertIn("PTHREAD_PRIO_INHERIT", t)
        self.assertIn("21069.8", t)

    def test_bounded_text_has_no_fix_advice(self):
        t = ex.rule_based(sample("BOUNDED_BLOCKING"))
        self.assertIn("BOUNDED_BLOCKING", t)
        self.assertNotIn("PTHREAD_PRIO_INHERIT", t)

    def test_empty(self):
        d = sample()
        d["locks"] = []
        d["summary"]["contended_locks"] = 0
        self.assertIn("No contended", ex.rule_based(d))

    def test_facts_hide_pids_and_addresses(self):
        s = json.dumps(ex.facts(sample()))
        self.assertNotIn("0x1", s)
        self.assertNotIn("pid", s)

    def test_request_contains_only_facts(self):
        r = ex.build_request(sample())
        p = r["messages"][0]["content"]
        self.assertIn("21069.8", p)
        self.assertNotIn("0x1", p)
        self.assertIn("ANALYZER TEXT", p)
        self.assertEqual(r["model"], ex.DEFAULT_MODEL)

    def test_call_api_with_fake_opener(self):
        seen = {}

        class R(io.BytesIO):
            def __enter__(s): return s
            def __exit__(s, *a): pass

        def opener(req, timeout):
            seen["key"] = req.get_header("Authorization")
            seen["url"] = req.full_url
            seen["body"] = json.loads(req.data)
            return R(json.dumps({"choices": [{"message": {"content": " hello "}}]}).encode())
        self.assertEqual(ex.call_api(sample(), "k123", opener=opener), "hello")
        self.assertEqual(seen["key"], "Bearer k123")
        self.assertTrue(seen["url"].startswith("https://api.meta.ai/"))
        self.assertEqual(seen["body"]["model"], "muse-spark-1.3")
        with self.assertRaises(ValueError):
            ex.call_api(sample(), "k", opener=opener, url="http://example.com/x")

    def test_local_call_fake_opener_and_think_fallback(self):
        import urllib.error
        calls = []

        class R(io.BytesIO):
            def __enter__(s): return s
            def __exit__(s, *a): pass

        def opener(req, timeout):
            body = json.loads(req.data)
            calls.append(body)
            if "think" in body:
                raise urllib.error.HTTPError(req.full_url, 400, "bad", {}, None)
            return R(json.dumps({"message": {"content": " ok "}}).encode())
        self.assertEqual(ex.call_local(sample(), "m:1b", "http://localhost:11434", opener=opener), "ok")
        self.assertEqual(len(calls), 2)
        self.assertNotIn("think", calls[1])
        self.assertEqual(calls[1]["model"], "m:1b")

    def test_is_local_url(self):
        self.assertTrue(ex.is_local_url("http://localhost:11434"))
        self.assertTrue(ex.is_local_url("http://127.0.0.1:8080"))
        self.assertFalse(ex.is_local_url("http://192.168.1.5:11434"))
        self.assertFalse(ex.is_local_url("https://example.com"))

    def test_main_refuses_non_local_url(self):
        with tempfile.TemporaryDirectory() as d:
            j = os.path.join(d, "a.json")
            json.dump(sample(), open(j, "w"))
            self.assertEqual(ex.main([j, "--local", "--local-url", "http://10.0.0.9:11434"]), 0)

    def test_html_escapes(self):
        d = sample()
        d["locks"][0]["reason"] = "<b>x</b>"
        h = ex.render_html(d, "a<b", "c<d")
        self.assertNotIn("<b>x</b>", h)
        self.assertIn("&lt;b&gt;x", h)
        self.assertIn("<!doctype html>", h)

    def test_main_writes_html_and_skips_remote_without_key(self):
        with tempfile.TemporaryDirectory() as d:
            j, h = os.path.join(d, "a.json"), os.path.join(d, "a.html")
            json.dump(sample(), open(j, "w"))
            os.environ.pop("META_API_KEY", None)
            self.assertEqual(ex.main([j, "--html", h, "--remote"]), 0)
            self.assertTrue(os.path.getsize(h) > 500)

    def test_bad_file(self):
        with tempfile.TemporaryDirectory() as d:
            j = os.path.join(d, "x.json")
            json.dump({"a": 1}, open(j, "w"))
            self.assertEqual(ex.main([j]), 2)


if __name__ == "__main__":
    unittest.main()
