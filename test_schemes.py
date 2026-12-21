from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from measure import save
from rotation import load, verify, render, decode, windows, table, TEAMS, Edge
from schemes import (action, blank, edit, from_doc, lineup, move, new_id, read_json,
                     rebuild, save_scheme, to_doc)
from studio import Workspace, retime, timings, calibrate

ROSTER = ("甲", "乙", "丙")


class SchemeTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.ws = Workspace(self.home)
        self.empty = blank("我的方案", ROSTER, 2)
        self.tap = action("U001", "tap", "e", 80, 170, "起手")
        self.swap = action("U002", "swap", "1", 70, 200, "换人")
        self.combo = action("U003", "combo", "SHIFT+w", 100, 130, "移动")
        self.p = rebuild(self.empty, items=(self.tap, self.swap, self.combo))

    def test_roundtrip_templates(self):
        for t in TEAMS:
            for keys in (True, False):
                p = load(t, keyboard=keys)
                restored = from_doc(to_doc(p))
                self.assertEqual(p, restored)
                self.assertEqual(render(p), render(restored))

    def test_user_roster_order(self):
        p = lineup(load("lily"), "心锁莉莉", ("心","锁暝","莉莉"), 3)
        self.assertEqual([a.keys[0] for a in p.items if a.kind=="swap"], list("1321213"))
        self.assertEqual(p.first, "莉莉")
        self.assertEqual(p.duration, 26800)
        self.assertEqual(len(list(windows(p))), 5)
        self.assertIn("心 / 锁暝 / 莉莉", table(p, True).decode())
        verify(p, render(p))

    def test_replacing_members(self):
        p = lineup(self.p, "新队", ("一","二","三"), 3)
        self.assertEqual([a.actor for a in p.items], ["三","一","一"])
        self.assertEqual(list(windows(p)), [])

    def test_blank_and_wait_only(self):
        q = edit(self.empty, 0, action("U001","wait","",0,4000,"准备"), insert=True)
        self.assertEqual(q.duration, 4000)
        self.assertEqual(edit(q,0), self.empty)
        self.ws.add(q)
        self.assertEqual(Workspace(self.home).plan, q)
        for p in (q, self.empty):
            with self.assertRaises(ValueError):
                render(p)

    def test_add_modify_remove(self):
        p = edit(self.empty,0,self.tap,insert=True)
        self.assertEqual(new_id(p), "U002")
        p = edit(p,1,self.swap,insert=True)
        p = edit(p,2,self.combo,insert=True)
        self.assertEqual(p,self.p)
        changed = edit(p,0,action("U001","hold","LEFTCLICK",999,0,"长按"))
        self.assertEqual(changed.items[1].start,999)
        self.assertEqual(edit(changed,1).items[-1].actor, "乙")
        self.assertEqual(p.items[0].hold,80)

    def test_move_across_switch(self):
        p = move(self.p,2,0)
        self.assertEqual([a.id for a in p.items], ["U003","U001","U002"])
        self.assertEqual([a.start for a in p.items], [0,230,480])
        self.assertEqual(p.items[0].actor,"乙")
        self.assertEqual(move(p,0,2),self.p)
        self.assertEqual(decode(render(p)), (p.edges,p.duration))

    def test_duplicate_switch_savable_not_exportable(self):
        p = edit(self.p,1,action("U002","swap","2",80,30,"重复"))
        self.ws.add(p)
        self.assertIn("U002", Workspace(self.home).plan.blocked)
        with self.assertRaises(ValueError):
            self.ws.export()
        self.ws.commit(edit(p,1))
        self.assertTrue(self.ws.export().exists())

    def test_single_pass_remapping(self):
        p = rebuild(self.p,mapping={"1":"4","e":"r","r":"q","w":"s"})
        self.assertEqual([x.keys for x in p.items],[("r",),("4",),("SHIFT","s")])
        self.assertEqual(p.items[1].actor,"甲")
        self.assertIn(b"RELEASE s\r\nRELEASE SHIFT",render(p))
        self.assertEqual(rebuild(p,mapping={}),self.p)
        self.assertEqual(retime(p,{"U001":(25,25)}).items[0].keys,("r",))

    def test_controller_mapping_and_keyboard_toggle(self):
        p = rebuild(self.p,mapping={"e":"RIGHTCLICK","1":"8"})
        q = retime(p, {}, keyboard=True)
        self.assertEqual(q.items[0].keys, ("k",))
        self.assertEqual(retime(q,{},keyboard=False), p)

    def test_conflict_rejected(self):
        for m in ({"1":"2"}, {"e":"3"}, {"w":"SHIFT"}, {"e":"CTRL"}, {"1":"GUI"}):
            with self.subTest(m=m), self.assertRaises(ValueError):
                rebuild(self.p,mapping=m)

    def test_independent_files_and_reopen(self):
        p = rebuild(self.p, mapping={"1":"9"})
        dest = self.home / "我的方案.wwrf.json"
        save_scheme(p,dest)
        original = dest.read_bytes()
        a = self.ws.import_scheme(dest)
        self.ws.commit(move(p,0,1))
        b = self.ws.import_scheme(dest)
        self.assertNotEqual(a,b)
        self.assertEqual(self.ws.plan,p)
        self.assertEqual(Workspace(self.home).plans,self.ws.plans)
        self.ws.remove_current()
        self.assertNotIn(b, self.ws.plans)
        self.assertEqual(dest.read_bytes(),original)
        with self.assertRaises(ValueError):
            self.ws.remove_current()

    def test_failed_import_unchanged(self):
        self.ws.add(self.p)
        before = self.ws.file.read_bytes()
        for key, value in [("name","../abc\nxx"),("roster",["a","b","a"]),("start_slot",True),
                           ("mapping",{"e":"e\nHOLD q"}),("actions",["STRING bad"]),
                           ("template","../../path"),("version",555),("keyboard_only",1)]:
            bad = to_doc(self.p)
            bad[key]=value
            file = self.home/"bad.json"
            file.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(ValueError):
                self.ws.import_scheme(file)
            self.assertEqual(self.ws.file.read_bytes(),before)
            self.assertEqual(self.ws.plan, self.p)

    def test_unknown_fields_and_nested_input(self):
        for field,value in [("keys",[["e"]]),("hold_ms",True),("wait_ms",1.5),("id","U002"),
                            ("label","=SUM()"),("kind","shell"),("cmd","REPEAT 1"),("hold_ms",10001)]:
            doc = to_doc(self.p)
            doc["actions"][0][field] = value
            with self.assertRaises(ValueError):
                from_doc(doc)
        file=self.home/"bad.json"
        file.write_text('{"x":1,"x":2}')
        with self.assertRaises(ValueError):
            read_json(file)

    def test_limits(self):
        for count, wait in [(101, 10),(20, 30000)]:
            doc = to_doc(self.p)
            row=doc["actions"][0]
            doc["actions"]=[dict(row,id=f"U{i:03}",wait_ms=wait) for i in range(count)]
            with self.assertRaises(ValueError):
                from_doc(doc)

    def test_old_settings_migrated_and_backed_up(self):
        data=dict(version=1,team="aemeath")
        for team in TEAMS:
            data[team] = dict(times=timings(load(team)),keyboard=team=="aemeath")
        data["lily"]["times"]["L03"]=(49,275)
        old=json.dumps(data).encode()
        self.ws.file.write_bytes(old)
        ws=Workspace(self.home)
        self.assertTrue(ws.plan.keyboard)
        ws.switch("lily")
        self.assertEqual(timings(ws.plan)["L03"],(49,275))
        self.assertEqual(next(self.home.glob("*.bak")).read_bytes(),old)
        self.assertEqual(Workspace(self.home).plans,ws.plans)

    def test_storage_failure_does_not_add_copy(self):
        with patch("schemes.os.replace",side_effect=PermissionError),self.assertRaises(PermissionError):
            self.ws.add(self.p)
        self.assertEqual(len(self.ws.plans),2)
        self.assertEqual(self.ws.team,"lily")

    def test_log_retains_custom_actions_and_mapping(self):
        p = rebuild(edit(self.p,2),mapping={"1":"4","e":"q"})
        folder,_=save(self.home,p,p.edges,"window_synthetic","end",datetime.now(timezone.utc),p.duration)
        self.assertEqual(calibrate(p, folder/"events.csv").candidate, p)
        with self.assertRaises(ValueError):
            calibrate(rebuild(p,mapping={}),folder/"summary.json")

    def test_combo_calibration_common_hold_and_gap(self):
        p = move(self.p,2,0)
        seq = p.edges
        seq[1] = Edge(4, "w", True)
        seq[2] = Edge(98, "w", False)
        seq[3] = Edge(103, "SHIFT", False)
        folder,_ = save(self.home,p,seq,"window_synthetic","end",datetime.now(timezone.utc),p.duration)
        for name in ("summary.json","comparison.csv"):
            q = calibrate(p,folder/name).candidate
            self.assertEqual((q.items[0].hold,q.items[0].wait), (94,127))
            self.assertEqual(q.items[0].keys, ("SHIFT","w"))

    def test_combo_reject_disjoint_keys(self):
        p = move(self.p,2,0)
        seq = p.edges
        seq[:4] = [Edge(0,"SHIFT",True),Edge(19,"SHIFT",False),Edge(22,"w",True),Edge(98,"w",False)]
        folder,_ = save(self.home,p,seq,"window_synthetic","end",datetime.now(timezone.utc),p.duration)
        with self.assertRaisesRegex(ValueError,"共同按压"):
            calibrate(p,folder/"events.csv")
