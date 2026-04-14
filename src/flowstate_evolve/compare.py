"""Old-vs-new scorecard comparison utilities."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_pass(path: str | Path) -> dict[str, Any]:
    with open(path) as f:
        return json.load(f)


def metric_rows(old: dict[str, Any], new: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = [
        _row("avg_score", old.get("avg_score", 0), new.get("avg_score", 0), "higher"),
        _row("pass_rate", old.get("pass_rate", 0), new.get("pass_rate", 0), "higher"),
        _row("total_turns", old.get("total_turns", 0), new.get("total_turns", 0), "lower"),
    ]

    old_dims = old.get("dimension_avgs") or {}
    new_dims = new.get("dimension_avgs") or {}
    for key in sorted(set(old_dims) | set(new_dims)):
        rows.append(_row(f"dimension.{key}", old_dims.get(key, 0), new_dims.get(key, 0), "higher"))

    old_layers = old.get("layer_failures") or {}
    new_layers = new.get("layer_failures") or {}
    for key in sorted(set(old_layers) | set(new_layers)):
        rows.append(_row(f"failures.{key}", old_layers.get(key, 0), new_layers.get(key, 0), "lower"))

    return rows


def compare_passes(old_path: str | Path, new_path: str | Path) -> dict[str, Any]:
    old = load_pass(old_path)
    new = load_pass(new_path)
    rows = metric_rows(old, new)
    return {
        "old_path": str(old_path),
        "new_path": str(new_path),
        "old_pass_number": old.get("pass_number"),
        "new_pass_number": new.get("pass_number"),
        "rows": rows,
        "summary": {
            "avg_score_delta": _num(new.get("avg_score", 0)) - _num(old.get("avg_score", 0)),
            "pass_rate_delta": _num(new.get("pass_rate", 0)) - _num(old.get("pass_rate", 0)),
            "fsm_failures_delta": _num((new.get("layer_failures") or {}).get("fsm", 0))
            - _num((old.get("layer_failures") or {}).get("fsm", 0)),
            "model_failures_delta": _num((new.get("layer_failures") or {}).get("model", 0))
            - _num((old.get("layer_failures") or {}).get("model", 0)),
        },
    }


def format_comparison(result: dict[str, Any]) -> str:
    lines = [
        f"old: {result['old_path']}",
        f"new: {result['new_path']}",
        "",
        f"{'metric':36} {'old':>10} {'new':>10} {'delta':>10} verdict",
        "-" * 78,
    ]
    for row in result["rows"]:
        lines.append(
            f"{row['metric']:36} {row['old']:10.3f} {row['new']:10.3f} "
            f"{row['delta']:+10.3f} {row['verdict']}"
        )
    return "\n".join(lines)


def _row(metric: str, old: Any, new: Any, direction: str) -> dict[str, Any]:
    old_num = _num(old)
    new_num = _num(new)
    delta = new_num - old_num
    if delta == 0:
        verdict = "flat"
    else:
        improved = new_num > old_num if direction == "higher" else new_num < old_num
        verdict = "better" if improved else "worse"
    return {
        "metric": metric,
        "old": old_num,
        "new": new_num,
        "delta": delta,
        "direction": direction,
        "verdict": verdict,
    }


def _num(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0
