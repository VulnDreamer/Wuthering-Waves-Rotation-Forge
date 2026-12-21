"""Wuthering Waves Rotation Forge CLI. Python 3.10+."""
import argparse
from pathlib import Path

from measure import simulate
from rotation import ROOT, TEAMS, build, load, verify, windows


def main():
    cli = argparse.ArgumentParser(description="Wuthering Waves Rotation Forge · 本地单轮 HID 实验")
    cli.add_argument("command", choices=("build", "check", "simulate", "listen"))
    cli.add_argument("team", choices=[*TEAMS, "all"], nargs="?", default="all")
    cli.add_argument("--out", type=Path, help="脚本和时间表目录")
    cli.add_argument("--logs", type=Path, default=ROOT / "logs", help="记录根目录")
    cli.add_argument("--set", action="append", default=[], metavar="ID.FIELD=MS", help="如 L09.wait_ms=300")
    cli.add_argument("--keyboard-only", action="store_true", help="用 j 和 k 替代左、右键")
    cli.add_argument("--realtime", action="store_true", help="按计划等待，限 simulate")
    args = cli.parse_args()
    if args.team == "all" and (args.command == "listen" or args.set):
        cli.error("监听或修改单项时请指定一队")
    if args.realtime and args.command != "simulate":
        cli.error("--realtime 仅用于 simulate")
    out = args.out or ROOT / ("keyboard" if args.keyboard_only else "tuned" if args.set else "output")
    try:
        for team in (TEAMS if args.team == "all" else [args.team]):
            plan = load(team, args.set, args.keyboard_only)
            print(f"{team} | {plan.title} | {len(plan.items)} rows | {len(plan.edges)} edges | {plan.duration} ms")
            for name, pair, gap, limit, status in windows(plan):
                if gap is None or not 0 < gap < limit:
                    print(f"请复核 {name} {pair} {gap} / {limit} ms {status}")
            if args.command in ("build", "check"):
                print(build(plan, out, check=args.command == "check"), out)
                continue
            data = (out / f"{team}.txt").read_bytes()
            verify(plan, data)
            if args.command == "simulate":
                path, stats = simulate(plan, data, args.logs, args.realtime)
                print(path, stats, flush=True)
                if stats["reason"] != "complete":
                    return 130
                if not stats["exact_edge_order"] or stats["open_keys"]:
                    return 1
            else:
                from listener import run
                run(plan, args.logs)
    except (ValueError, OSError) as error:
        cli.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
