"""A closed, single-pass Flipper Zero 1.5.1 script subset. No HID output API."""
import csv
from dataclasses import dataclass
from hashlib import sha256
import io
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
TEAMS = {"lily": ("莉莉", "锁暝", "心"), "aemeath": ("爱弥斯", "达妮娅", "千咲")}
START = {"lily": "莉莉", "aemeath": "千咲"}
BUTTONS = {"LEFTCLICK", "RIGHTCLICK"}
KEYS = set("0123456789abcdefghijklmnopqrstuvwxyz") | BUTTONS | {"SHIFT", "SPACE"}
SAFE = {"LEFTCLICK": "j", "RIGHTCLICK": "k"}
GATE = "WAIT_FOR_BUTTON_PRESS"
FIELDS = "id actor kind input hold_ms wait_ms action check".split()
MAX_ACTIONS = 100
MAX_MS = 180_000

# Source windows and their input-time proxies are described in docs/mechanics.md.
WINDOWS = {
    "lily": [
        ("L12", "L29", 30000, "莉莉延奏至心终结 R"),
        ("L13", "L15", 5000, "锁暝取得同奏至切心"),
        ("L15", "L19", 8000, "锁暝首次延奏至心转相"),
        ("L19", "L20", 5000, "心转相取得同奏至切锁暝"),
        ("L23", "L29", 8000, "锁暝再次延奏至心终结 R"),
    ],
    "aemeath": [
        ("A08", "A11", 15000, "千咲解放至锯环终结"),
        ("A13", "A34", 20000, "千咲延奏至第二次光翼共奏"),
        ("A16", "A23", 12000, "达妮娅幻灭强化至第二次解放"),
        ("A25", "A36", 30000, "达妮娅延奏至爱弥斯终结"),
        ("A28", "A36", 60000, "爱弥斯过载至终结"),
    ],
}


@dataclass(frozen=True)
class Action:
    id: str
    actor: str
    kind: str
    keys: tuple[str, ...]
    hold: int
    wait: int
    label: str
    check: str
    start: int
    logical: tuple[str, ...] = ()

    @property
    def end(self):
        return self.start + self.hold


@dataclass(frozen=True)
class Edge:
    ms: float
    key: str
    down: bool


@dataclass(frozen=True)
class Plan:
    team: str
    items: tuple[Action, ...]
    keyboard: bool = False
    roster: tuple[str, ...] = ()
    opening: int = 1
    mapping: tuple[tuple[str, str], ...] = ()
    name: str = ""

    @property
    def duration(self):
        return self.items[-1].end + self.items[-1].wait if self.items else 0

    @property
    def edges(self):
        return [event for a in self.items for event in (
            [Edge(a.start, k, True) for k in a.keys] +
            [Edge(a.end, k, False) for k in reversed(a.keys)])]

    @property
    def title(self):
        return " / ".join(self.roster)

    @property
    def first(self):
        return self.roster[self.opening-1]

    @property
    def blocked(self):
        if not any(a.keys for a in self.items):
            return "请至少添加一个按键动作。"
        active = self.first
        for a in self.items:
            if a.kind == "swap" and a.actor == active:
                return f"{a.id} 重复切换到场上角色，请调整或删除该行。"
            active = a.actor
        return ""


def parse_overrides(values):
    edits = {}
    for value in values:
        m = re.fullmatch(r"([A-Z][0-9]{2,3})\.(hold_ms|wait_ms)=([0-9]{1,5})", value)
        if not m or m.groups()[:2] in edits:
            raise ValueError(f"参数错误或重复 {value}，示例 L09.hold_ms=3100")
        edits[m.groups()[:2]] = m[3]
    return edits


def load(team, overrides=(), keyboard=False, *, folder=ROOT / "profiles"):
    edits = parse_overrides(overrides)
    items, seen, actor, now = [], set(), START[team], 0
    with (folder / (team + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise ValueError(f"{team} 表头错误")
        for r in reader:
            def require(ok, reason):
                if not ok:
                    raise ValueError(f"{team} 第 {reader.line_num} 行 {reason}")

            require(None not in r and None not in r.values(), "列数错误")
            aid, kind = r["id"], r["kind"]
            require(re.fullmatch(r"[A-Z][0-9]{2,3}", aid) and aid not in seen, "动作编号错误或重复")
            seen.add(aid)
            for field in ("hold_ms", "wait_ms"):
                r[field] = edits.pop((aid, field), r[field])
                require(re.fullmatch(r"[0-9]{1,5}", r[field]), f"{field} 需要非负整数")
            hold, wait = int(r["hold_ms"]), int(r["wait_ms"])
            require(hold <= 10000 and wait <= 30000, "超过实验时长限制")
            keys = tuple(r["input"].split("+")) if r["input"] else ()
            require(kind in ("wait", "tap", "hold", "swap", "combo"), "未知动作")
            require(len(set(keys)) == len(keys) and set(keys) <= KEYS, "按键不在白名单内或重复")
            if kind == "wait":
                require(not keys and hold == 0 and wait > 0, "等待动作仅使用 wait_ms")
            else:
                require(hold > 0, "按压时长必须为正")
                require((2 <= len(keys) <= 5) if kind == "combo" else len(keys) == 1, "按键数量错误")
            if kind == "swap":
                require(keys[0] in ("1", "2", "3"), "换人必须指定槽位")
                target = TEAMS[team][int(keys[0]) - 1]
                require(target != actor, "不可切到当前角色")
                actor = target
            else:
                require(not set(keys).intersection("123"), "请用 swap 切换角色")
            require(actor == r["actor"], "角色与槽位不符")
            logical = keys
            if keyboard:
                keys = tuple(SAFE.get(k, k) for k in keys)
                require(len(set(keys)) == len(keys), "纯键盘映射冲突")
            for name in ["action", "check"]:
                require(re.fullmatch(r"[^=+@\-\s|][^|\r\n]{0,99}", r[name]), "说明字段格式错误")
            items.append(Action(aid, actor, kind, keys, hold, wait, r["action"], r["check"], now, logical))
            now += hold + wait
            require(len(items) <= MAX_ACTIONS and now <= MAX_MS, "超过单轮上限")
    if edits:
        raise ValueError(f"找不到要调整的动作 {list(edits)}")
    if not any(a.keys for a in items) or actor != START[team]:
        raise ValueError("单轮须有输入且返回起始角色")
    return Plan(team, tuple(items), keyboard, TEAMS[team], TEAMS[team].index(START[team])+1,
                name=" · ".join(TEAMS[team]))


def render(plan):
    if plan.blocked:
        raise ValueError(plan.blocked)
    mode = "KEYBOARD" if plan.keyboard else "MOUSE"
    lines = [f"REM WWRF {plan.team} {mode} ONCE - UNCALIBRATED", GATE]
    for a in plan.items:
        lines.append(f"REM {a.id} {a.kind} {a.start}ms")
        if a.keys:
            lines.extend("HOLD " + k for k in a.keys)
            lines.append(f"DELAY {a.hold}")
            lines.extend("RELEASE " + k for k in reversed(a.keys))
        if a.wait:
            lines.append(f"DELAY {a.wait}")
    return ("\r\n".join(lines) + "\r\n").encode("ascii")


def decode(data):
    """Parse only the emitted subset. Reject any output before manual confirmation."""
    now, armed, held, events = 0, False, [], []
    for n, line in enumerate(data.decode("ascii").split("\n"), 1):
        line = line.removesuffix("\r")
        if not line or re.fullmatch(r"REM [ -~]{1,100}", line):
            continue
        if not armed and line == GATE:
            armed = True
            continue
        cmd, _, arg = line.partition(" ")
        if not armed:
            raise ValueError(f"第 {n} 行缺少手动确认")
        if cmd == "DELAY" and re.fullmatch("[1-9][0-9]{0,4}", arg) and int(arg) <= 30000:
            now += int(arg)
        elif cmd == "HOLD" and arg in KEYS and arg not in held and len(held) < 5:
            held.append(arg)
            events.append(Edge(now, arg, True))
        elif cmd == "RELEASE" and held and held[-1] == arg:
            held.pop()
            events.append(Edge(now, arg, False))
        else:
            raise ValueError(f"第 {n} 行指令或按键顺序错误")
        if now > MAX_MS or len(events) > MAX_ACTIONS * 10:
            raise ValueError("脚本超过单轮上限")
    if not events or held:
        raise ValueError(f"没有输入或仍有按键未释放 {held}")
    return events, now


def verify(plan, data):
    edges, duration = decode(data)
    if edges != plan.edges or duration != plan.duration or data != render(plan):
        raise ValueError("TXT 与动作表不一致，请重新生成或选择匹配的参数")
    return edges


def windows(plan):
    if plan.team not in WINDOWS or set(plan.roster) != set(TEAMS[plan.team]):
        return
    base = load(plan.team)
    if [(a.id, a.actor, a.kind) for a in plan.items] != [(a.id, a.actor, a.kind) for a in base.items]:
        return
    starts = {a.id: a.start for a in plan.items}
    for left, right, limit, name in WINDOWS[plan.team]:
        gap = starts[right] - starts[left] if left in starts and right in starts else None
        status = ("检查编号或顺序" if gap is None or gap <= 0 else
                  "达到或超过参考时长" if gap >= limit else "间隔小于参考时长")
        yield [name, left + " → " + right, gap, limit, status]


def table(plan, markdown=False):
    cols = ["编号", "角色", "动作", "按键", "开始_ms", "释放_ms", "按住_ms", "后等_ms", "说明", "观察条件", "时间依据"]
    rows = [cols]
    for a in plan.items:
        source = "攻略约值，待实测" if a.id == "A01" and a.wait == 4000 else "实验设定，待实测"
        rows.append([a.id, a.actor, a.kind, "+".join(a.keys) or "—", a.start,
                     a.end if a.keys else "—", a.hold, a.wait, a.label, a.check, source])
    if markdown:
        rows.insert(1, ["---"] * len(cols))
        head = (f"# {plan.title} · 单次启动轴\n\n起始角色为{plan.first}。手动确认后从 0 ms 开始，"
                f"共 {len(plan.items)} 行，计划 {plan.duration} ms。换人行标注目标角色。"
                "观察条件仅作人工核对。所有按压和等待均待实测。\n\n")
        body = "".join("| " + " | ".join(map(str, row)) + " |\n" for row in rows)
        audit = ("\n## 增益与状态的时间核对\n\n"
                 "按两个动作的计划按下时刻相减。触发、命中、时停和换人提前结束均未模拟，实际覆盖待实测。\n\n"
                 "| 状态 | 动作 | 输入间隔_ms | 参考时长_ms | 核对结果 |\n|---|---|---|---|---|\n")
        for row in windows(plan):
            audit += "| " + " | ".join("—" if x is None else str(x) for x in row) + " |\n"
        return (head + body + audit).encode()
    out = io.StringIO(newline="")
    csv.writer(out).writerows(rows)
    return out.getvalue().encode("utf-8-sig")


def products(plan):
    data = render(plan)
    verify(plan, data)
    return {"txt": data, "csv": table(plan), "md": table(plan, True)}


def build(plan, out, *, check=False):
    for ext, payload in products(plan).items():
        path = out / (plan.team + "." + ext)
        if not check:
            out.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
        if path.read_bytes() != payload:
            raise ValueError(f"文件过期或被修改 {path}")
    return sha256(render(plan)).hexdigest()
