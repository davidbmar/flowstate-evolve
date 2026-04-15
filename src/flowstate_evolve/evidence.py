"""Evidence normalization for flowstate-evolve.

The analyzer should not depend on one app's pass-file shape.  This module
normalizes scored app traces into one JSONL contract that any Flowstate
consumer can produce.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable


EvidenceRecord = dict[str, Any]


def load_json(path: str | Path) -> Any:
    with open(path) as f:
        return json.load(f)


def iter_jsonl(path: str | Path) -> Iterable[EvidenceRecord]:
    """Yield JSON objects from a JSONL evidence file."""
    with open(path) as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}:{line_no}: invalid JSON: {e}") from e
            if not isinstance(obj, dict):
                raise ValueError(f"{path}:{line_no}: evidence record must be an object")
            yield obj


def write_jsonl(records: Iterable[EvidenceRecord], path: str | Path) -> int:
    """Write evidence records as JSONL. Returns number of records written."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with open(out, "w") as f:
        for record in records:
            f.write(json.dumps(record, sort_keys=True) + "\n")
            count += 1
    return count


def phone_pass_to_evidence(path: str | Path, *, flow_id: str = "phone_agent_hybrid") -> list[EvidenceRecord]:
    """Normalize a phone-agent-scheduler pass_*.json file to evidence records."""
    pass_path = Path(path)
    data = load_json(pass_path)
    pass_number = data.get("pass_number")
    run_id = f"{pass_path.stem}" if pass_number is None else f"pass_{int(pass_number):03d}"

    records: list[EvidenceRecord] = []
    for call in data.get("calls", []):
        conversation_id = call.get("conversation_id")
        training_id = call.get("training_id")
        scenario = call.get("scenario") or {}
        previous_state: str | None = None
        previous_slots: dict[str, Any] = {}

        for turn in call.get("turns", []):
            state = turn.get("state") or "UNKNOWN"
            substate = turn.get("sub_state") or ""
            slots_after = _slot_snapshot(turn)
            transition = {
                "from": previous_state,
                "to": state,
                "reason": "observed_sequence" if previous_state and previous_state != state else "",
            }
            record: EvidenceRecord = {
                "schema_version": 1,
                "source": "phone-agent-scheduler",
                "run_id": run_id,
                "pass_number": pass_number,
                "conversation_id": conversation_id,
                "case_id": training_id,
                "scenario": scenario,
                "turn_number": turn.get("turn_number"),
                "flow_id": flow_id,
                "state": state,
                "substate": substate,
                "substate_type": turn.get("sub_state_type") or "",
                "caller": turn.get("caller_said") or "",
                "assistant": turn.get("agent_said") or "",
                "slots_before": previous_slots,
                "slots_after": slots_after,
                "transition": transition,
                "tools_called": turn.get("tools_called") or [],
                "scores": turn.get("scores") or {},
                "overall": turn.get("overall"),
                "issues": turn.get("issues") or [],
                "metadata": {
                    "response_source": turn.get("response_source") or "",
                    "template_text": turn.get("template_text") or "",
                    "duration_ms": turn.get("duration_ms", 0),
                    "slots_filled": turn.get("slots_filled"),
                    "slots_total": turn.get("slots_total"),
                },
            }
            records.append(record)
            previous_state = state
            previous_slots = slots_after
    return records


def evidence_to_analyzer_turn(record: EvidenceRecord) -> dict[str, Any]:
    """Convert normalized evidence to the analyzer's current turn shape."""
    transition = record.get("transition") or {}
    metadata = record.get("metadata") or {}
    return {
        "turn_number": record.get("turn_number"),
        "caller_said": record.get("caller") or "",
        "agent_said": record.get("assistant") or "",
        "state": record.get("state") or "UNKNOWN",
        "scores": record.get("scores") or {},
        "issues": record.get("issues") or [],
        "overall": record.get("overall"),
        "response_source": metadata.get("response_source", ""),
        "template_text": metadata.get("template_text", ""),
        "sub_state": record.get("substate") or "",
        "sub_state_type": record.get("substate_type") or "",
        "duration_ms": metadata.get("duration_ms", 0),
        "tools_called": record.get("tools_called") or [],
        "slots_filled": metadata.get("slots_filled"),
        "slots_total": metadata.get("slots_total"),
        "_pass_number": record.get("pass_number"),
        "_conversation_id": record.get("conversation_id"),
        "_training_id": record.get("case_id"),
        "_scenario": record.get("scenario") or {},
        "_previous_state": transition.get("from"),
    }


def load_evidence_turns(path: str | Path) -> list[dict[str, Any]]:
    """Load normalized evidence JSONL and convert it for the analyzer."""
    return [evidence_to_analyzer_turn(record) for record in iter_jsonl(path)]


def _slot_snapshot(turn: dict[str, Any]) -> dict[str, Any]:
    """Best-effort slot snapshot from phone pass turn data.

    Current pass files do not include full slots per turn, so we preserve the
    slot-count metadata and leave this object extensible for richer exporters.
    """
    slots = turn.get("slots")
    if isinstance(slots, dict):
        return dict(slots)
    collected = turn.get("collected")
    if isinstance(collected, dict):
        return dict(collected)
    return {}
