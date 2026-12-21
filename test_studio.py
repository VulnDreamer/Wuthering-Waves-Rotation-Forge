from datetime import datetime, timezone
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from measure import save
from rotation import Edge, load, verify
from studio import Workspace, calibrate, retime, timings


class StudioTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "测试 with spaces"
        self.ws = Workspace(self.home)
        self.plan = self.ws.plan

    def log(self, plan=None, delay=8, events=None, mode="window"):
        p = plan or self.plan
        if events is None:
            events = [Edge(e.ms + 502.1 + (0 if e.down else delay), e.key, e.down) for e in p.edges]
        folder, _ = save(self.home, p, events, mode, "end", datetime.now(timezone.utc), 50000)
        return folder

    def test_round_trip_export(self):
        for t in ("lily", "aemeath"):
            self.ws.switch(t)
            a = self.ws.plan.items[1]
            p = retime(self.ws.plan, {a.id: (123, 456)}, keyboard=True)
            self.ws.commit(p)
            a, b = self.ws.export(), self.ws.export()
            self.assertNotEqual(a, b)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            verify(p, a.read_bytes())
        again = Workspace(self.home)
        self.assertEqual(again.plans, self.ws.plans)
        self.assertEqual(again.team, "aemeath")

    def test_undo_by_team(self):
        self.ws.commit(retime(self.plan, {"L02": (112, 348)}))
        self.ws.switch("aemeath")
        self.assertFalse(self.ws.undo())
        self.ws.switch("lily")
        self.assertTrue(self.ws.undo())
        self.assertEqual(self.ws.plan, self.plan)
        self.assertEqual(Workspace(self.home).plan, self.plan)

    def test_no_change_on_failed_save(self):
        with patch("studio.os.replace", side_effect=PermissionError), self.assertRaises(PermissionError):
            self.ws.commit(retime(self.plan, {"L01": (91, 3)}))
        self.assertEqual(self.ws.plan, self.plan)
        self.assertFalse(self.ws.undo())

    def test_corrupt_settings_backed_up(self):
        self.home.mkdir()
        self.ws.file.write_text("invalid")
        again = Workspace(self.home)
        self.assertTrue(again.warning)
        again.switch("aemeath")
        self.assertEqual(next(self.home.glob("*.bak")).read_text(), "invalid")

    def test_observed_interval_and_unknown_ends(self):
        p = load("aemeath")
        folder = self.log(p)
        for name in ("events.csv", "comparison.csv", "summary.json"):
            proposal = calibrate(p, folder/name)
            q = proposal.candidate
            self.assertEqual(q.items[0].wait, 4000)
            self.assertEqual(q.items[1].hold, 68)
            self.assertEqual(q.items[1].wait, p.items[1].wait-8)
            self.assertEqual(q.items[-1].wait, p.items[-1].wait)
            self.assertEqual(q.duration, p.duration+8)
            self.assertEqual(p, proposal.base)
            self.assertEqual(self.plan, self.ws.plan)

    def test_inverse(self):
        result = calibrate(self.plan, self.log()/"events.csv", compensate=True)
        self.assertEqual(timings(result.candidate)["L01"], (52, 368))
        self.assertEqual(result.candidate.duration, self.plan.duration-8)

    def test_repeat_and_standalone(self):
        events = self.plan.edges
        events.insert(1, Edge(10,"LEFTCLICK",True))
        raw = self.log(events=events)/"events.csv"
        simple = self.home / "manual.csv"
        simple.write_bytes(raw.read_bytes())
        proposal = calibrate(self.plan, simple)
        self.assertEqual(proposal.repeats, 1)
        self.assertEqual(proposal.candidate, self.plan)
        self.assertIn("无来源", proposal.source)

    def test_partial_or_wrong_input(self):
        events = self.plan.edges
        for bad in [events[:-1], events[2:], events[:-2], [Edge(0,"r",False)]+events,
                    [Edge(0,"q",True), Edge(39,"q",False)]+events[2:]]:
            with self.assertRaises(ValueError):
                calibrate(self.plan, self.log(events=bad)/"events.csv")

    def test_wrong_team_or_edited_script(self):
        f = self.log() / "events.csv"
        for other in (load("aemeath"), load("lily",keyboard=True), retime(self.plan, {"L02": (200, 400)})):
            with self.assertRaises(ValueError):
                calibrate(other, f)

    def test_bad_imports(self):
        self.home.mkdir()
        f = self.home / "bad.csv"
        for content in ("a,b,c\n", "elapsed_ms,key,edge\nNaN,e,down\n",
                        "elapsed_ms,key,edge\n100,e,open\n", "x"*1000001,
                        "elapsed_ms,key,edge\n1,r,up\n0,e,down\n"):
            f.write_text(content, encoding="utf-8")
            with self.assertRaises(ValueError):
                calibrate(self.plan, f)

    def test_invalid_compensation(self):
        with self.assertRaises(ValueError):
            calibrate(self.plan, self.log(delay=70)/"events.csv", compensate=True)

    def test_overlapping(self):
        events = self.plan.edges
        events[3] = Edge(870, "LEFTCLICK", False)
        events.sort(key=lambda e: e.ms)
        with self.assertRaisesRegex(ValueError, "重叠"):
            calibrate(self.plan, self.log(events=events)/"events.csv")

    def test_synthetic_identification(self):
        for mode in ("virtual", "sleep", "window_synthetic"):
            self.assertIn("非实测", calibrate(self.plan, self.log(mode=mode)/"summary.json").source)

    def test_no_idle_with_empty_wait(self):
        with self.assertRaises(ValueError):
            retime(load("aemeath"), {"A01": (0, 0)})
        with self.assertRaises(ValueError):
            retime(self.plan, {"L01": (0, 50)})


if __name__ == "__main__":
    unittest.main()
