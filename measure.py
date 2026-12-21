"""Window and offline measurement share an event format, never an OS input sender."""
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import time

from rotation import Edge, render, verify


@dataclass
class Stroke:
    key: str
    start: float
    end: float | None = None
    aid: str = ""


def pair(events):
    strokes, held, anomalies = [], {}, []
    last = -1
    for event in events:
        key, stamp = event.key, event.ms
        if stamp < last or stamp < 0:
            raise ValueError("记录时钟逆序")
        last = stamp
        if event.down:
            if key in held:
                anomalies.append(("repeat", key, stamp))
                continue
            held[key] = Stroke(key, stamp)
            strokes.append(held[key])
        elif key in held:
            held.pop(key).end = stamp
        else:
            anomalies.append(("orphan_up", key, stamp))
    return strokes, anomalies, list(held)


def align(expected, actual, offset):
    """Sequence alignment. Equal names only. Time breaks ties for repeated taps."""
    m = len(actual)
    costs = list(range(m + 1))
    trace = [bytearray(m + 1)]
    for i, e in enumerate(expected, 1):
        row, path = [i], bytearray(m + 1)
        for j, a in enumerate(actual, 1):
            choices = [(costs[j] + 1, 1), (row[-1] + 1, 2)]
            if a.key == e.key:
                diff = abs(a.start - e.start - offset)
                # Monotone bounded cost keeps widely separated repeated keys distinguishable.
                choices.append((costs[j - 1] + diff / (diff + 500), 0))
            score, path[j] = min(choices)
            row.append(score)
        costs = row
        trace.append(path)
    i, j = len(expected), m
    result = []
    while i or j:
        op = 2 if not i else 1 if not j else trace[i][j]
        result.append((expected[i - 1] if op != 2 else None, actual[j - 1] if op != 1 else None))
        i -= op != 2
        j -= op != 1
    return result[::-1]


def compare(plan, events, *, window):
    expected = [Stroke(k, a.start, a.end, a.id) for a in plan.items for k in a.keys]
    actual, anomalies, held = pair(events)
    offset = actual[0].start - expected[0].start if window and actual else 0
    matches = align(expected, actual, offset)
    if window:
        anchor = next(((e, a) for e, a in matches if e and a), None)
        if anchor:
            offset = anchor[1].start - anchor[0].start
    rows, starts, lengths = [], [], []
    missing = extra = 0
    for e, a in matches:
        status = "missing" if not a else "extra" if not e else "open" if a.end is None else "paired"
        missing += not a
        extra += not e
        hold = (a.end - a.start) if a and a.end is not None else None
        delta = a.start - offset - e.start if e and a else None
        up_delta = a.end - offset - e.end if e and a and a.end is not None else None
        hold_delta = hold - (e.end - e.start) if e and hold is not None else None
        if delta is not None:
            starts.append(abs(delta))
        if hold_delta is not None:
            lengths.append(abs(hold_delta))
        row = [e.aid if e else "", (e or a).key, status, e.start if e else None,
               a.start if a else None, delta, e.end if e else None,
               a.end if a else None, up_delta, e.end - e.start if e else None, hold, hold_delta]
        rows.append([round(x, 3) if isinstance(x, float) else x for x in row])
    order = [(x.key, x.down) for x in events] == [(x.key, x.down) for x in plan.edges]
    stats = dict(expected=len(expected), observed=len(actual), missing=missing, extra=extra,
                 open_keys=held, anomalies=anomalies, exact_edge_order=order,
                 alignment_offset_ms=round(offset, 3),
                 max_abs_down_ms=round(max(starts), 3) if starts else None,
                 mean_abs_down_ms=round(statistics.mean(starts), 3) if starts else None,
                 max_abs_hold_ms=round(max(lengths), 3) if lengths else None)
    return rows, stats


def save(base: Path, plan, events, mode, reason, started, elapsed):
    rows, stats = compare(plan, events, window=mode.startswith("window"))
    stats.update(team=plan.team, mode=mode, reason=reason, armed_utc=started.isoformat(),
                 script_sha256=hashlib.sha256(render(plan)).hexdigest(), plan_ms=plan.duration,
                 elapsed_ms=round(elapsed, 3), keyboard_only=plan.keyboard)
    path = base / (started.strftime("%Y%m%dT%H%M%S_%fZ") + "_" + plan.team + "_" + mode)
    path.mkdir(parents=True, exist_ok=False)
    with (path / "events.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["elapsed_ms", "key", "edge"])
        writer.writerows([f"{e.ms:.3f}", e.key, "down" if e.down else "up"] for e in events)
    with (path / "comparison.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow("id key status plan_down_ms observed_down_ms delta_down_ms plan_up_ms "
                        "observed_up_ms delta_up_ms plan_hold_ms observed_hold_ms delta_hold_ms".split())
        writer.writerows(rows)
    (path / "summary.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path, stats


def simulate(plan, data, out, realtime=False):
    decoded = verify(plan, data)
    events, held, previous = [], [], 0
    mode = "sleep" if realtime else "virtual"
    started = datetime.now(timezone.utc)
    t0 = time.perf_counter_ns()
    reason = "complete"

    def clock():
        return (time.perf_counter_ns() - t0) / 1e6 if realtime else previous

    try:
        for edge in decoded:
            if realtime and edge.ms > previous:
                time.sleep((edge.ms - previous) / 1000)
            previous = edge.ms
            events.append(Edge(clock(), edge.key, edge.down))
            if edge.down:
                held.append(edge.key)
            else:
                held.remove(edge.key)
        if realtime and plan.duration > previous:
            time.sleep((plan.duration - previous) / 1000)
        previous = plan.duration
    except KeyboardInterrupt:
        reason = "cancelled"
    finally:
        # Only the private simulated sink can be cleared here. Never invent an actual up event.
        held.clear()
    return save(out, plan, events, mode, reason, started, clock())
