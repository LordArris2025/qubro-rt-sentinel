"""Unit tests for host/analyzer/trace_analyzer.py. Run: python3 -m unittest discover -s tests -v"""
import os
import random
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "host", "analyzer"))
import trace_analyzer as ta  # noqa: E402

PRIO = {2: 50, 3: 10, 4: 30}


def load(name):
    with open(os.path.join(HERE, "fixtures", name)) as f:
        lines = f.read().splitlines()
    return lines


def run(lines, prio=None, **kw):
    events, cps = ta.parse_trace(lines)
    return ta.analyze(events, cps, prio, **kw)


class NoPi(unittest.TestCase):
    def test_with_priorities(self):
        r = run(load("excerpt_nopi.txt"), PRIO)
        self.assertEqual(len(r["locks"]), 1)
        lk = r["locks"][0]
        self.assertEqual(lk["waiter_tid"], 2)
        self.assertEqual(lk["mutex"], "0x2b71456040")
        self.assertAlmostEqual(lk["blocked_us"], 21069.8, delta=0.5)
        self.assertEqual(lk["holder_tid"], 3)
        self.assertAlmostEqual(lk["holder_run_us"], 3016, delta=30)
        tid4 = [o for o in lk["others"] if o["tid"] == 4][0]
        self.assertLessEqual(tid4["run_us"], 18050.6 + 1)
        self.assertGreater(tid4["run_us"], 17800)
        self.assertEqual(lk["verdict"], ta.V_INVERSION)

    def test_without_priorities(self):
        lk = run(load("excerpt_nopi.txt"))["locks"][0]
        self.assertEqual(lk["verdict"], ta.V_CANDIDATE)


class WithPi(unittest.TestCase):
    def test_bounded(self):
        r = run(load("excerpt_pi.txt"), PRIO)
        self.assertEqual(len(r["locks"]), 1)
        lk = r["locks"][0]
        self.assertEqual(lk["mutex"], "0x3bb7af7040")
        self.assertAlmostEqual(lk["blocked_us"], 3011.5, delta=0.5)
        self.assertEqual(lk["holder_tid"], 3)
        self.assertEqual(lk["verdict"], ta.V_BOUNDED)


class Robustness(unittest.TestCase):
    def test_shuffled_lines(self):
        lines = [l for l in load("excerpt_nopi.txt") if l.startswith("t:0x")]
        header = [l for l in load("excerpt_nopi.txt") if "CYCLES" in l]
        random.Random(7).shuffle(lines)
        lk = run(header + lines, PRIO)["locks"][0]
        self.assertAlmostEqual(lk["blocked_us"], 21069.8, delta=0.5)
        self.assertEqual(lk["verdict"], ta.V_INVERSION)

    def test_uncontended_lock_gives_no_record(self):
        lines = [
            "  TRACE_CYCLES_PER_SEC:: 1000000000",
            "t:0x1000 CPU:00 THREAD          :THRUNNING          pid:1 tid:2 ",
            "t:0x2000 CPU:00 KER_CALL        :SYNC_MUTEX_LOCK/80 sync_p:0x0000000000aaaa",
            "t:0x2500 CPU:00 KER_EXIT        :SYNC_MUTEX_LOCK/80 ret_val:0 empty:0x00000000",
            "t:0x3000 CPU:00 KER_CALL        :SYNC_MUTEX_UNLOCK/81 sync_p:0x0000000000aaaa",
        ]
        r = run(lines, min_us=0)
        self.assertEqual(r["locks"], [])
        self.assertEqual(r["summary"]["contended_locks"], 0)

    def test_min_us_filters_short_waits(self):
        r = run(load("excerpt_pi.txt"), PRIO, min_us=5000)
        self.assertEqual(r["locks"], [])

    def test_pid_filter(self):
        self.assertEqual(len(run(load("excerpt_pi.txt"), pid_filter=843805)["locks"]), 1)
        self.assertEqual(run(load("excerpt_pi.txt"), pid_filter=1)["locks"], [])

    def test_no_unlock_gives_unknown_holder(self):
        lines = [l for l in load("excerpt_pi.txt") if "SYNC_MUTEX_UNLOCK" not in l]
        lk = run(lines, PRIO)["locks"][0]
        self.assertEqual(lk["verdict"], ta.V_UNKNOWN)

    def test_thmuon_mutex_is_ignored(self):
        lines = load("excerpt_nopi.txt") + [
            "t:0xeb7b8000000 CPU:00 THREAD          :THMUON_MUTEX       pid:761885 tid:4 "]
        lk = run(lines, PRIO)["locks"][0]
        self.assertAlmostEqual(lk["blocked_us"], 21069.8, delta=0.5)


if __name__ == "__main__":
    unittest.main()
