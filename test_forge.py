import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from rotation import (BUTTONS, Edge, GATE, ROOT, TEAMS, build, decode, load,
                      products, render, verify, windows)
from measure import compare, pair, save, simulate


class Profiles(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.original = (ROOT / "profiles" / "lily.csv").read_text(encoding="utf-8-sig")

    def altered(self, before, after):
        self.assertIn(before, self.original)
        (self.tmp / "lily.csv").write_text(self.original.replace(before, after, 1), encoding="utf-8")
        return load("lily", folder=self.tmp)

    def test_roundtrip_and_roster(self):
        for team, (ms, swaps, count) in {"lily": (26800, "3123231", 36), "aemeath": (30560, "213", 41)}.items():
            p = load(team)
            raw = products(p)["txt"]
            self.assertEqual(len(p.edges), 2 * count)
            self.assertEqual(p.duration, ms)
            self.assertEqual("".join(a.keys[0] for a in p.items if a.kind == "swap"), swaps)
            self.assertEqual(raw.decode("ascii").splitlines()[1], GATE)
            self.assertEqual(raw.count(GATE.encode()), 1)
            self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
            self.assertNotIn(b"DELAY 0", raw)
            self.assertEqual(decode(raw), (p.edges, ms))
            self.assertEqual(p.items[0].actor, p.items[-1].actor)
            self.assertTrue(all(0 < gap < limit for _, _, gap, limit, _ in windows(p)))

    def test_all_switches_and_hold_order(self):
        for team in TEAMS:
            p = load(team)
            for a in p.items:
                if a.kind == "swap":
                    self.assertEqual(a.actor, TEAMS[team][int(a.keys[0])-1])
            self.assertFalse(pair(p.edges)[2])

    def test_keyboard(self):
        for t in TEAMS:
            p = load(t, keyboard=True)
            self.assertFalse(BUTTONS & {e.key for e in p.edges})
            self.assertEqual(p.duration, load(t).duration)
            verify(p, render(p))
        self.assertIn(b"HOLD k", render(load("lily", keyboard=True)))

    def test_tuning_does_not_change_other_holds(self):
        base = load("lily")
        p = load("lily", ["L09.hold_ms=3000", "L09.wait_ms=420"])
        self.assertEqual(p.items[8].start, base.items[8].start)
        self.assertEqual(p.items[9].start, base.items[9].start + 40)
        self.assertEqual(p.duration, base.duration+40)
        self.assertEqual(p.items[9].hold, base.items[9].hold)
        self.assertIn(b"DELAY 3000\r\nRELEASE LEFTCLICK\r\nDELAY 420", render(p))

    def test_adjustment_warnings(self):
        p = load("lily", ["L14.wait_ms=5000"])
        self.assertIn("达到或超过参考时长", products(p)["md"].decode())
        p = load("aemeath", ["A01.wait_ms=2000"])
        self.assertEqual(p.edges[0].ms, 2000)
        self.assertNotIn("攻略约值", products(p)["md"].decode())

    def test_invalid_overrides(self):
        for edit in ("L90.wait_ms=10", "L10.hold_ms=0", "L10.hold_ms=10001", "L10.wait_ms=-2",
                     "L10.wait_ms=3.5", "L10.wait_ms=30001", "L10.hold_ms=2\nHOLD e"):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                load("lily", [edit])
        with self.assertRaises(ValueError):
            load("lily", ["L01.wait_ms=5"] * 2)
        with self.assertRaises(ValueError):
            load("aemeath", ["A01.wait_ms=0"])

    def test_combo(self):
        p = self.altered("tap,LEFTCLICK,60", "combo,SHIFT+w+LEFTCLICK,60")
        self.assertIn(b"HOLD SHIFT\r\nHOLD w\r\nHOLD LEFTCLICK\r\nDELAY 60\r\n"
                      b"RELEASE LEFTCLICK\r\nRELEASE w\r\nRELEASE SHIFT", render(p))
        verify(p, render(p))
        self.assertTrue(compare(p, p.edges, window=True)[1]["exact_edge_order"])

    def test_bad_csv(self):
        for src, dst in [("swap,3", "swap,2"), ("L02", "L01"), ("tap,LEFTCLICK", "combo,w+w"),
                         ("tap,LEFTCLICK", "combo,w+e+r+q+f+d"), ("tap,LEFTCLICK", "tap,3"),
                         ("tap,LEFTCLICK", "tap,GUI"), ("tap,LEFTCLICK", "text,hello"),
                         ("开场普攻 1", "=1+3"), ("tap,LEFTCLICK", 'tap,"e\nHOLD w"')]:
            with self.subTest(dst=dst), self.assertRaises(ValueError):
                self.altered(src, dst)

    def test_reject_unknown_or_unbalanced_instructions(self):
        for data in [b"HOLD e", b"ID 0000:0000", b"REPEAT 1", b"HOLD e\nRELEASE q",
                     b"DELAY 0", b"DELAY -1", b"HOLD e\nHOLD e", b"HOLD GUI",
                     b"WAIT_FOR_BUTTON_PRESS", b"HOLD e\nHOLD q\nRELEASE e\nRELEASE q",
                     b"HOLD q\nHOLD e\nHOLD r\nHOLD t\nHOLD y\nHOLD u"]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                decode(GATE.encode()+b"\n"+data)
        with self.assertRaises(ValueError):
            decode(b"HOLD e\nRELEASE e")

    def test_tampered_script_and_stale_timeline(self):
        p = load("lily")
        with self.assertRaises(ValueError):
            verify(p, render(p).replace(b"DELAY 60", b"DELAY 61", 1))
        build(p, self.tmp)
        build(p, self.tmp, check=True)
        (self.tmp / "lily.csv").write_bytes(b"old")
        with self.assertRaises(ValueError):
            build(p, self.tmp, check=True)

    def test_frames_never_claimed(self):
        for team in TEAMS:
            p = load(team)
            rows = products(p)["csv"].decode("utf-8-sig").splitlines()
            self.assertEqual(len(rows), len(p.items)+1)
            self.assertTrue(all("待实测" in r for r in rows[1:]))


class Measurement(unittest.TestCase):
    def test_first_input_and_delay(self):
        p = load("aemeath")
        shifted = [Edge(e.ms+813, e.key, e.down) for e in p.edges]
        shifted[3] = Edge(shifted[3].ms + 17, shifted[3].key, False)
        rows, s = compare(p, shifted, window=True)
        self.assertEqual(s["alignment_offset_ms"], 813)
        self.assertEqual(s["max_abs_down_ms"], 0)
        self.assertEqual(rows[1][-1], 17)
        self.assertEqual(rows[1][8], 17)

    def test_missing_repeated_tap(self):
        p = load("lily")
        events = p.edges
        del events[48:50]
        rows, s = compare(p, events, window=True)
        self.assertEqual([r[0] for r in rows if r[2] == "missing"], ["L25"])
        self.assertEqual(s["max_abs_down_ms"], 0)
        self.assertFalse(s["exact_edge_order"])

    def test_extra_click(self):
        p = load("lily")
        events = p.edges
        events[2:2] = [Edge(112, "q", True), Edge(162, "q", False)]
        rows, s = compare(p, events, window=True)
        self.assertEqual([r[1] for r in rows if r[2] == "extra"], ["q"])
        self.assertEqual(s["extra"], 1)
        self.assertEqual(s["missing"], 0)

    def test_repeats_and_orphan(self):
        raw = [Edge(0,"e",False), Edge(1,"e",True), Edge(400,"e",True), Edge(600,"e",False)]
        strokes, errors, held = pair(raw)
        self.assertEqual([e[0] for e in errors], ["orphan_up","repeat"])
        self.assertEqual(strokes[0].end - strokes[0].start, 599)
        self.assertFalse(held)

    def test_empty_and_unreleased(self):
        p = load("lily")
        self.assertEqual(compare(p, [], window=True)[1]["missing"], 36)
        rows, s = compare(p, p.edges[:1], window=True)
        self.assertEqual(s["open_keys"], ["LEFTCLICK"])
        self.assertIsNone(rows[0][-1])
        self.assertIsNone(rows[0][7])
        self.assertEqual(rows[0][2], "open")

    def test_clock_error(self):
        with self.assertRaises(ValueError):
            pair([Edge(2,"r",True), Edge(1,"r",False)])

    def test_export(self):
        p = load("lily")
        with tempfile.TemporaryDirectory() as d:
            path, s = save(Path(d), p, p.edges, "virtual", "complete", datetime.now(timezone.utc), p.duration)
            self.assertEqual(json.loads((path/"summary.json").read_text(encoding="utf-8")), s)
            with (path/"comparison.csv").open(encoding="utf-8-sig") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(rows[8]["observed_hold_ms"], "3100")

    def test_cancel_no_synthetic_keyup(self):
        p = load("lily")
        with tempfile.TemporaryDirectory() as d, patch("measure.time.sleep", side_effect=KeyboardInterrupt):
            path, s = simulate(p, render(p), Path(d), True)
            self.assertEqual(s["reason"], "cancelled")
            self.assertEqual(s["open_keys"], ["LEFTCLICK"])
            self.assertNotIn(",up", (path/"events.csv").read_text(encoding="utf-8-sig"))


if __name__ == "__main__":
    unittest.main()
