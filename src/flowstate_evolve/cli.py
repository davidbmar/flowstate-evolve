"""Command line interface for flowstate-evolve."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from flowstate_evolve.analyzer import analyze
from flowstate_evolve.compare import compare_passes, format_comparison


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="flowstate-evolve")
    sub = parser.add_subparsers(dest="cmd", required=True)

    analyze_p = sub.add_parser("analyze", help="Analyze state-level evolution opportunities.")
    analyze_p.add_argument("--flow", type=Path, required=True)
    analyze_p.add_argument("--passes", type=Path, required=True)
    analyze_p.add_argument("--out", type=Path, required=True)
    analyze_p.add_argument("--json", action="store_true")

    compare_p = sub.add_parser("compare", help="Compare old and new pass scorecards.")
    compare_p.add_argument("--old", type=Path, required=True)
    compare_p.add_argument("--new", type=Path, required=True)
    compare_p.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)

    if args.cmd == "analyze":
        report = analyze(args.flow, args.passes, args.out)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print(f"loaded {report['turns_loaded']} scored turns")
            print(f"wrote {args.out / 'state_evolution_report.json'}")
            for action in report["actions"]:
                subject = action.get("state") or " + ".join(action.get("states", []))
                print(
                    f"{action['action']:>14}  {subject:<36} "
                    f"{action.get('confidence', '')}  {action.get('reason', '')}"
                )
        return 0

    if args.cmd == "compare":
        result = compare_passes(args.old, args.new)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(format_comparison(result))
        return 0

    parser.error(f"unknown command: {args.cmd}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
