"""State and calibration for the desktop app. No Tk or input simulation here."""
from dataclasses import dataclass, replace
from datetime import datetime
import csv
from hashlib import sha256
import io
import json
import math
import os
from pathlib import Path
import shutil
from schemes import from_doc, to_doc, rebuild, read_json, require, write_json

from measure import pair
from rotation import Edge, TEAMS, load, render, verify


def timings(plan):
    return {a.id: (a.hold, a.wait) for a in plan.items}


def retime(plan, changes, *, keyboard=None):
    require(set(changes) <= set(timings(plan)), "时间参数中包含未知动作。")
    rows = []
    for a in plan.items:
        h, w = changes.get(a.id, (a.hold, a.wait))
        rows.append(replace(a, hold=h, wait=w))
    return rebuild(plan, items=rows, keyboard=plan.keyboard if keyboard is None else keyboard)


def read_small(file):
    with file.open("rb") as f:
        data = f.read(1_000_001)
    if len(data) > 1_000_000:
        raise ValueError("文件过大，请选择单次记录。")
    return data.decode("utf-8-sig")


def json_file(file):
    try:
        obj = json.loads(read_small(file))
    except (RecursionError, json.JSONDecodeError) as exc:
        raise ValueError("JSON 结构无效。") from exc
    if not isinstance(obj, dict):
        raise ValueError("JSON 需要对象结构。")
    return obj


class Workspace:
    """Edits are independent per team. A failed write leaves the active draft intact."""
    def __init__(self, directory):
        self.home = Path(directory)
        self.file = self.home / "settings.json"
        self.team = "lily"
        self.plans = {t: load(t) for t in TEAMS}
        self.history = {t: [] for t in TEAMS}
        self.warning = ""
        self.legacy = False
        if self.file.is_file():
            try:
                data = read_json(self.file, 32_000_000)
                require(type(data) is dict and type(data["version"]) is int, "存档格式错误")
                plans = {}
                if data["version"] == 1:
                    for t in TEAMS:
                        d = data[t]
                        require(isinstance(d["times"], dict) and type(d["keyboard"]) is bool
                                and set(d["times"]) == set(timings(self.plans[t])), "旧版存档缺少动作")
                        plans[t] = retime(self.plans[t], d["times"], keyboard=d["keyboard"])
                    self.legacy = True
                elif data["version"] == 2:
                    require(type(data["plans"]) is dict and set(TEAMS) <= set(data["plans"]),
                            "存档缺少内置方案")
                    for t, doc in data["plans"].items():
                        require(t in TEAMS or (t.startswith("user-") and t[5:].isdecimal()), "未知存档编号")
                        plans[t] = from_doc(doc)
                        require(t not in TEAMS or plans[t].team == t, "内置方案模板错误")
                else:
                    raise ValueError("未知存档版本")
                require(data["team"] in plans, "上次方案不存在")
                self.plans, self.team = plans, data["team"]
                self.history = {t: [] for t in plans}
            except (ValueError, TypeError, OSError, KeyError) as exc:
                self.warning = f"无法读取设置，已加载默认值。下次保存将备份原设置。{exc}"

    @property
    def plan(self):
        return self.plans[self.team]

    def persist(self, plans, team):
        data = {"version": 2, "team": team, "plans": {k: to_doc(v) for k, v in plans.items()}}
        require(len(json.dumps(data, ensure_ascii=False, indent=2).encode()) < 32_000_000,
                "本地方案库已满，请先另存并移除闲置方案。")
        if (self.warning or self.legacy) and self.file.is_file():
            backup = self.home / f"settings-{datetime.now():%Y%m%d-%H%M%S-%f}.bak"
            shutil.copyfile(self.file, backup)
        write_json(self.file, data)
        self.warning, self.legacy = "", False

    def switch(self, team):
        if team not in self.plans:
            raise ValueError("未找到方案")
        self.persist(self.plans, team)
        self.team = team

    def add(self, plan):
        plan = rebuild(plan)
        idx = next(i for i in range(1, len(self.plans)+2) if f"user-{i}" not in self.plans)
        key = f"user-{idx}"
        self.persist({**self.plans, key: plan}, key)
        self.team, self.plans[key], self.history[key] = key, plan, []
        return key

    def import_scheme(self, file):
        return self.add(from_doc(read_json(file)))

    def remove_current(self):
        require(self.team not in TEAMS, "不能移除内置方案。")
        plans = {k: v for k, v in self.plans.items() if k != self.team}
        self.persist(plans, "lily")
        del self.history[self.team]
        self.team, self.plans = "lily", plans

    def commit(self, plan, *, undo=False):
        if plan.team != self.plan.team:
            raise ValueError("阵容已切换，请重新导入日志。")
        plan = rebuild(plan)
        if plan == self.plan:
            return False
        self.persist({**self.plans, self.team: plan}, self.team)
        history = self.history[self.team]
        if undo:
            history.pop()
        else:
            history.append(self.plan)
            del history[:-80]
        self.plans[self.team] = plan
        return True

    def undo(self):
        stack = self.history[self.team]
        return bool(stack) and self.commit(stack[-1], undo=True)

    def export(self, folder=None):
        folder = Path(folder) if folder else self.home / "exports"
        plan = self.plan
        data = render(plan)
        verify(plan, data)
        folder.mkdir(parents=True, exist_ok=True)
        mode = "keys" if plan.keyboard else "mouse"
        dest = folder / f"{self.team}_{mode}_{datetime.now():%Y%m%d_%H%M%S_%f}.txt"
        with dest.open("xb") as f:
            f.write(data)
        verify(plan, dest.read_bytes())
        return dest


@dataclass(frozen=True)
class Proposal:
    base: object
    candidate: object
    source: str
    rows: list
    repeats: int


def timestamp(value):
    x = float(value)
    if not math.isfinite(x) or not 0 <= x <= 600000:
        raise ValueError("时间戳超出范围。")
    return x


def records(file, plan):
    file = Path(file)
    summary = file if file.suffix.lower() == ".json" else file.with_name("summary.json")
    source = "独立 CSV · 无来源摘要"
    if summary.is_file():
        meta = json_file(summary)
        if meta.get("team") != plan.team or meta.get("keyboard_only") is not plan.keyboard:
            raise ValueError("阵容或键鼠模式与这份记录不一致，请切回录制时的模式。")
        if meta.get("script_sha256") != sha256(render(plan)).hexdigest():
            raise ValueError("日志对应另一版 TXT。请恢复录制时的参数，或按当前时间轴重新记录。")
        source = {"window": "前台窗口记录", "window_synthetic": "合成测试 · 非实测",
                  "sleep": "本机定时模拟 · 非实测", "virtual": "虚拟回放 · 非实测"}.get(
                      meta.get("mode"), "未知记录来源")
        if file == summary:
            file = summary.with_name("events.csv")
    rows = csv.DictReader(io.StringIO(read_small(file), newline=""), strict=True)
    cols = rows.fieldnames or []
    if len(set(cols)) != len(cols):
        raise ValueError("日志存在重复列。")
    raw = cols == ["elapsed_ms", "key", "edge"]
    comparison = {"id", "key", "status", "observed_down_ms", "observed_up_ms"} <= set(cols)
    if not raw and not comparison:
        raise ValueError("请选择 HID 测试器生成的 events.csv、comparison.csv 或 summary.json。")
    actions = [a for a in plan.items if a.keys]
    expected = [(a.id, k) for a in actions for k in a.keys]
    require(expected, "请先添加可执行动作。")
    events = []
    for i, r in enumerate(rows):
        if i >= 3000 or None in r or None in r.values():
            raise ValueError("日志行数或字段不正确。")
        if raw:
            if r["edge"] not in ("down", "up"):
                raise ValueError("事件类型必须是 down 或 up。")
            events.append(Edge(timestamp(r["elapsed_ms"]), r["key"], r["edge"] == "down"))
        else:
            if i >= len(expected) or r["status"] != "paired" or (r["id"],r["key"]) != expected[i]:
                raise ValueError("日志含未配对输入或编号错位，未更改时间轴。")
            events.append(Edge(timestamp(r["observed_down_ms"]), r["key"], True))
            events.append(Edge(timestamp(r["observed_up_ms"]), r["key"], False))
    if not raw:
        # Comparison files contain one row per key, including overlapping chord members.
        events.sort(key=lambda e: e.ms)
    strokes, anomalies, held = pair(events)
    if held or any(x[0] != "repeat" for x in anomalies):
        raise ValueError("存在未松开的按键或孤立松开事件，请检查设备后重新记录。")
    if [s.key for s in strokes] != [k for _, k in expected]:
        raise ValueError(f"共收到 {len(strokes)} 次按压，应为 {len(expected)} 次。请检查多按、漏按和按键顺序。")
    groups = []
    pos = 0
    for a in actions:
        group = strokes[pos:pos+len(a.keys)]
        pos += len(group)
        common = min(s.end for s in group) - max(s.start for s in group)
        require(common > 0, f"{a.id} 无有效共同按压时间，请核对按键记录。")
        groups.append((group[0].start, max(s.end for s in group), common))
    return source, groups, len(anomalies)


def calibrate(plan, file, *, compensate=False):
    """Fit local hold/gap measurements. Never apply a cumulative drift to each gap."""
    try:
        source, groups, repeats = records(file, plan)
    except (csv.Error, TypeError, IndexError) as exc:
        raise ValueError("日志字段错误，请重新选择文件。") from exc
    rows, changes = [], {}
    locations = [i for i, a in enumerate(plan.items) if a.keys]
    for n, (i, (_, end, hold)) in enumerate(zip(locations, groups)):
        a = plan.items[i]
        gap = None
        if n + 1 < len(groups):
            if groups[n+1][0] < end:
                raise ValueError(f"{a.id} 与下一个动作重叠，无法转换为顺序按键。")
            if locations[n+1] == i+1:
                gap = groups[n+1][0] - end
        def adjust(old, measured):
            if measured is None:
                return old
            return round(2*old - measured if compensate else measured)
        h, w = adjust(a.hold, hold), adjust(a.wait, gap)
        if not (1 <= h <= 10000 and 0 <= w <= 30000):
            raise ValueError(f"{a.id} 的建议值超过范围，未修改。请检查日志或改用另一种校准方式。")
        changes[a.id] = h, w
        rows.append((a.id, a.label, a.hold, round(hold, 2), h, a.wait,
                     "—" if gap is None else round(gap, 2), w))
    return Proposal(plan, retime(plan, changes), source, rows, repeats)
