"""Portable WWRF documents. Only logical inputs are stored; all derived state is rebuilt."""
from dataclasses import replace
import json
import os
from pathlib import Path
import re
import tempfile

from rotation import Action, Plan, KEYS, MAX_ACTIONS, MAX_MS, SAFE, TEAMS

FORMAT = "wwrf"
VERSION = 1
SLOTS = ("1", "2", "3")
KINDS = {"tap": "点按", "hold": "长按", "combo": "组合键", "swap": "换人", "wait": "等待"}
COMMON = ("LEFTCLICK", "RIGHTCLICK", "e", "r", "q", "f", "SPACE", "SHIFT", *SLOTS)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def clean(s, length):
    return (isinstance(s, str) and 1 <= len(s) <= length and s == s.strip()
            and s.isprintable() and "|" not in s and s[0] not in "=+-@")


def exact(obj, names):
    require(type(obj) is dict and set(obj) == set(names.split()), "方案字段缺失或包含未知字段。")


def unique(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result), "JSON 含重复字段。")
    return result


def read_json(path, limit=1_000_000):
    with Path(path).open("rb") as f:
        raw = f.read(limit+1)
    require(len(raw) <= limit, "文件过大。")
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
    except (RecursionError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError("无法解析 JSON，请选择本软件保存的方案。") from exc


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def key_name(value):
    token = value.strip()
    return token.lower() if len(token) == 1 else token.upper()


def rebuild(plan, *, items=None, mapping=None, **changes):
    """Validate a draft, then derive actor, output key and start time in one pass."""
    p = replace(plan, **changes)
    require(isinstance(p.team, str) and p.team in (*TEAMS, "custom"), "未知的方案模板。")
    require(clean(p.name, 32), "方案名需为 1–32 个可见字符。")
    require(len(p.roster) == 3 and all(clean(s, 10) for s in p.roster)
            and len({s.casefold() for s in p.roster}) == 3, "请填写 3 个不同的角色名，每个最多 10 字。")
    require(type(p.opening) is int and 1 <= p.opening <= 3, "起始槽位应为 1–3。")
    require(type(p.keyboard) is bool, "输入模式格式错误。")
    keys = dict(p.mapping) if mapping is None else mapping
    require(type(keys) is dict and all(k in KEYS and isinstance(v, str) and v in KEYS
                                      for k, v in keys.items()), "映射中包含不支持的按键。")
    bindings = tuple(sorted((k, v) for k, v in keys.items() if k != v))

    def physical(key):
        value = keys.get(key, key)
        return SAFE.get(value, value) if p.keyboard else value

    slots = {physical(k) for k in SLOTS}
    require(len(slots) == 3, "三个角色的切换键不能重复。")
    rows = p.items if items is None else items
    require(len(rows) <= MAX_ACTIONS, "单轮最多 100 行动作。")
    result, seen, now, actor = [], set(), 0, p.first
    for a in rows:
        require(isinstance(a.id, str) and re.fullmatch("[A-Z][0-9]{2,3}", a.id)
                and a.id not in seen, "动作编号无效或重复。")
        seen.add(a.id)
        require(isinstance(a.kind, str) and a.kind in KINDS, f"{a.id} 动作类型无效。")
        require(clean(a.label, 100) and clean(a.check, 100), f"{a.id} 名称或观察条件无效。")
        require(type(a.hold) is int and 0 <= a.hold <= 10000 and
                type(a.wait) is int and 0 <= a.wait <= 30000, f"{a.id} 按压或等待超出范围。")
        source = a.logical
        require(all(isinstance(k, str) and k in KEYS for k in source), f"{a.id} 包含不支持的按键。")
        mapped = tuple(physical(k) for k in source)
        require(len(mapped) == len(set(mapped)), f"{a.id} 组合键映射后有重复。")
        if a.kind == "wait":
            require(not source and a.hold == 0 and a.wait > 0, f"{a.id} 等待动作只填写正数等待时间。")
        else:
            require(a.hold > 0, f"{a.id} 按压时间至少为 1 ms。")
            require((2 <= len(source) <= 5) if a.kind == "combo" else len(source) == 1,
                    f"{a.id} 组合键需 2–5 个键，其他输入需 1 个键。")
            if a.kind == "swap":
                require(source[0] in SLOTS, f"{a.id} 换人请选择槽位 1–3。")
                actor = p.roster[int(source[0])-1]
            else:
                require(not set(source).intersection(SLOTS), f"{a.id} 请用换人动作选择角色。")
                require(not slots.intersection(mapped), f"{a.id} 实际输入与换人键冲突。")
        result.append(replace(a, actor=actor, keys=mapped, start=now))
        now += a.hold + a.wait
        require(now <= MAX_MS, "单轮不能超过 180 秒。")
    return replace(p, items=tuple(result), mapping=bindings)


def blank(name, roster, opening):
    return rebuild(Plan("custom", (), roster=tuple(roster), opening=opening, name=name))


def lineup(plan, name, roster, opening):
    roster = tuple(roster)
    rows = plan.items
    if sorted(roster) == sorted(plan.roster):
        # Same characters in new slots: keep targeting the same people.
        rows = [replace(a, logical=(str(roster.index(a.actor)+1),)) if a.kind == "swap" else a
                for a in rows]
    return rebuild(plan, name=name, roster=roster, opening=opening, items=rows)


def new_id(plan):
    used = {a.id for a in plan.items}
    return next(f"U{i:03}" for i in range(1, MAX_ACTIONS+2) if f"U{i:03}" not in used)


def action(aid, kind, inputs, hold, wait, label, check="待实测"):
    tokens = tuple(key_name(k) for k in inputs.split("+")) if inputs.strip() else ()
    return Action(aid, "", kind, (), hold, wait, label.strip(), check.strip(), 0, tokens)


def edit(plan, index, value=None, *, insert=False):
    rows = list(plan.items)
    require(0 <= index < len(rows) + int(insert), "请先选中动作。")
    if insert:
        rows.insert(index, value)
    elif value is None:
        rows.pop(index)
    else:
        rows[index] = value
    return rebuild(plan, items=rows)


def move(plan, index, target):
    rows = list(plan.items)
    require(0 <= index < len(rows) and 0 <= target < len(rows), "移动位置超出时间轴。")
    rows.insert(target, rows.pop(index))
    return rebuild(plan, items=rows)


def to_doc(p):
    return dict(format=FORMAT, version=VERSION, template=p.team, name=p.name, roster=list(p.roster),
                start_slot=p.opening, keyboard_only=p.keyboard, mapping=dict(p.mapping),
                actions=[dict(id=a.id, kind=a.kind, keys=list(a.logical), hold_ms=a.hold,
                              wait_ms=a.wait, label=a.label, check=a.check) for a in p.items])


def from_doc(data):
    exact(data, "format version template name roster start_slot keyboard_only mapping actions")
    require(data["format"] == FORMAT and type(data["version"]) is int
            and data["version"] == VERSION, "无法识别此方案版本。")
    require(type(data["roster"]) is list and type(data["actions"]) is list
            and type(data["mapping"]) is dict and len(data["actions"]) <= MAX_ACTIONS, "方案结构无效。")
    rows = []
    for r in data["actions"]:
        exact(r, "id kind keys hold_ms wait_ms label check")
        require(type(r["keys"]) is list and len(r["keys"]) <= 5, "输入列表无效。")
        rows.append(Action(r["id"], "", r["kind"], (), r["hold_ms"], r["wait_ms"],
                           r["label"], r["check"], 0, tuple(r["keys"])))
    return rebuild(Plan(data["template"], tuple(rows), data["keyboard_only"], tuple(data["roster"]),
                        data["start_slot"], name=data["name"]), mapping=data["mapping"])


def save_scheme(plan, path):
    data = to_doc(plan)
    require(from_doc(data) == plan, "方案校验失败，未写入文件。")
    write_json(path, data)
