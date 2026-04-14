"""State evolution analysis for Flowstate-style YAML flows.

This module is intentionally conservative.  It does not mutate live flows by
default; it turns recorded trajectories into state-level evidence and produces
candidate recommendations that can be validated before promotion.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml


LOW_SCORE_THRESHOLD = 5.0
MERGE_MIN_PAIR_COUNT = 4
MERGE_MIN_PAIR_RATE = 0.72


_PHONE_RE = re.compile(r"\b(?:\+?1[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b")
_ADDRESS_RE = re.compile(
    r"\b\d{2,6}\s+[A-Za-z0-9][A-Za-z0-9 .'-]*(?:street|st|avenue|ave|road|rd|drive|dr|lane|ln|court|ct|boulevard|blvd|way)\b",
    re.IGNORECASE,
)
_NAME_RE = re.compile(r"\b(?:my name is|name'?s|this is|i am|i'm)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", re.IGNORECASE)
_TIME_RE = re.compile(
    r"\b(?:today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)?|"
    r"morning|afternoon|evening|noon)\b",
    re.IGNORECASE,
)
_URGENCY_RE = re.compile(r"\b(?:emergency|urgent|asap|right away|burst|spraying|flood|flooding|overflowing|sewer|backing up)\b", re.IGNORECASE)
_DECLINE_RE = re.compile(r"\b(?:never mind|cancel|not now|i'?ll do it|we'?ll handle|try that ourselves|have .* try that)\b", re.IGNORECASE)
_CONFIRM_YES_RE = re.compile(r"\b(?:yes|yeah|yep|correct|that'?s right|book it|confirm|go ahead|sounds good|perfect)\b", re.IGNORECASE)
_AMBIGUOUS_TIME_RE = re.compile(r"\b(?:soon|how fast|earliest|whenever|as soon as possible|this afternoon|later)\b", re.IGNORECASE)


@dataclass
class StateEvidence:
    """Aggregated evidence for one runtime state."""

    state: str
    turns: int = 0
    low_turns: int = 0
    score_total: float = 0.0
    weakest_dimensions: Counter[str] = field(default_factory=Counter)
    layers: Counter[str] = field(default_factory=Counter)
    issue_terms: Counter[str] = field(default_factory=Counter)
    observed_facts: Counter[str] = field(default_factory=Counter)
    response_smells: Counter[str] = field(default_factory=Counter)
    next_states: Counter[str] = field(default_factory=Counter)
    examples: list[dict[str, Any]] = field(default_factory=list)

    @property
    def avg_score(self) -> float:
        return self.score_total / self.turns if self.turns else 0.0

    @property
    def low_rate(self) -> float:
        return self.low_turns / self.turns if self.turns else 0.0


def load_yaml(path: Path) -> dict[str, Any]:
    with open(path) as f:
        return yaml.safe_load(f) or {}


def load_json(path: Path) -> Any:
    with open(path) as f:
        return json.load(f)


def iter_turns_from_passes(passes_dir: Path) -> list[dict[str, Any]]:
    """Load scored turns from pass_*.json files."""
    turns: list[dict[str, Any]] = []
    for path in sorted(passes_dir.glob("pass_*.json")):
        if path.name.endswith("_failures.json"):
            continue
        try:
            data = load_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        pass_number = data.get("pass_number")
        for call in data.get("calls", []):
            previous_state: str | None = None
            for turn in call.get("turns", []):
                row = dict(turn)
                row["_pass_number"] = pass_number
                row["_conversation_id"] = call.get("conversation_id")
                row["_training_id"] = call.get("training_id")
                row["_scenario"] = call.get("scenario", {})
                row["_previous_state"] = previous_state
                previous_state = row.get("state") or previous_state
                turns.append(row)
    return turns


def _weakest_dimension(scores: dict[str, Any]) -> str:
    numeric = {k: float(v) for k, v in scores.items() if isinstance(v, int | float)}
    if not numeric:
        return "unknown"
    return min(numeric, key=numeric.get)


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z][a-z_'-]{3,}", text.lower())
    stop = {
        "agent", "caller", "failed", "should", "with", "that", "this", "instead",
        "without", "response", "information", "specific", "provided", "current",
        "turn", "state", "slot", "slots", "model",
    }
    return [w for w in words if w not in stop]


def _fact_tags(text: str) -> set[str]:
    tags: set[str] = set()
    if _PHONE_RE.search(text):
        tags.add("phone")
    if _ADDRESS_RE.search(text):
        tags.add("address")
    if _NAME_RE.search(text):
        tags.add("name")
    if _TIME_RE.search(text):
        tags.add("time")
    if _URGENCY_RE.search(text):
        tags.add("urgency")
    if _DECLINE_RE.search(text):
        tags.add("decline")
    if _CONFIRM_YES_RE.search(text):
        tags.add("confirmation_language")
    if _AMBIGUOUS_TIME_RE.search(text):
        tags.add("ambiguous_time")
    return tags


def _response_smells(caller: str, agent: str) -> set[str]:
    tags: set[str] = set()
    caller_tags = _fact_tags(caller)
    agent_lower = agent.lower()
    if "phone" in caller_tags and "phone number" in agent_lower and "?" in agent:
        tags.add("reasked_phone")
    if "name" in caller_tags and re.search(r"\b(name|who am i speaking)\b", agent_lower) and "?" in agent:
        tags.add("reasked_name")
    if "address" in caller_tags and re.search(r"\b(address|where)\b", agent_lower) and "?" in agent:
        tags.add("reasked_address")
    if "decline" in caller_tags and re.search(r"\b(name|address|time|schedule|appointment)\b", agent_lower):
        tags.add("missed_decline")
    if "urgency" in caller_tags and not re.search(r"\b(urgent|emergency|right away|as soon|priority|soon)\b", agent_lower):
        tags.add("missed_urgency")
    if "ambiguous_time" in caller_tags and re.search(r"\b(scheduled|booked|got you down)\b", agent_lower):
        tags.add("accepted_ambiguous_time")
    return tags


def build_state_evidence(turns: list[dict[str, Any]]) -> dict[str, StateEvidence]:
    by_state: dict[str, StateEvidence] = {}
    last_by_conversation: dict[str, str] = {}

    for turn in turns:
        state = turn.get("state") or "UNKNOWN"
        ev = by_state.setdefault(state, StateEvidence(state=state))
        score = float(turn.get("overall") or 0.0)
        ev.turns += 1
        ev.score_total += score
        if score < LOW_SCORE_THRESHOLD:
            ev.low_turns += 1

        scores = turn.get("scores") or {}
        ev.weakest_dimensions[_weakest_dimension(scores)] += 1
        for issue in turn.get("issues") or []:
            layer = issue.get("layer") or "unknown"
            ev.layers[layer] += 1
            for tok in _tokens(issue.get("description") or ""):
                ev.issue_terms[tok] += 1

        caller = turn.get("caller_said") or ""
        agent = turn.get("agent_said") or ""
        ev.observed_facts.update(_fact_tags(caller))
        ev.response_smells.update(_response_smells(caller, agent))

        conv_id = turn.get("_conversation_id") or ""
        previous = last_by_conversation.get(conv_id)
        if previous:
            by_state.setdefault(previous, StateEvidence(state=previous)).next_states[state] += 1
        last_by_conversation[conv_id] = state

        if score < LOW_SCORE_THRESHOLD and len(ev.examples) < 5:
            ev.examples.append({
                "pass": turn.get("_pass_number"),
                "conversation_id": turn.get("_conversation_id"),
                "turn": turn.get("turn_number"),
                "score": score,
                "caller": caller,
                "agent": agent,
                "issues": turn.get("issues") or [],
            })

    return by_state


def _yaml_state_summary(flow: dict[str, Any], state_name: str) -> dict[str, Any]:
    state = (flow.get("states") or {}).get(state_name) or {}
    transitions = state.get("transitions") or []
    if isinstance(transitions, dict):
        transition_targets = list(transitions)
    else:
        transition_targets = [t.get("to") or t.get("to_state") for t in transitions if isinstance(t, dict) and (t.get("to") or t.get("to_state"))]
    return {
        "goal": state.get("goal", ""),
        "required_output_slots": state.get("required_output_slots") or [],
        "on_enter_tools": state.get("on_enter_tools") or [],
        "transition_targets": transition_targets,
        "has_turn_prompt": bool(state.get("turn_prompt")),
        "has_enter_prompt": bool(state.get("enter_prompt")),
    }


def _state_complexity(flow: dict[str, Any], state_name: str) -> int:
    state = (flow.get("states") or {}).get(state_name) or {}
    prompt = "\n".join(str(state.get(k) or "") for k in ("enter_prompt", "turn_prompt"))
    return (
        len(state.get("required_output_slots") or []) * 4
        + len(state.get("transitions") or []) * 2
        + len(state.get("on_enter_tools") or []) * 3
        + len(re.findall(r"\b(PRIORITY|RULES|CRITICAL|NEVER|OFF-TOPIC|EXTRACTION|ASKING|ESCALATION)\b", prompt))
    )


def recommend_state_actions(flow: dict[str, Any], evidence: dict[str, StateEvidence]) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    states = flow.get("states") or {}

    for name in states:
        ev = evidence.get(name)
        summary = _yaml_state_summary(flow, name)
        complexity = _state_complexity(flow, name)
        if not ev:
            actions.append({
                "action": "skip",
                "state": name,
                "confidence": "low",
                "reason": "No scored runtime evidence for this state yet.",
                "state_summary": summary,
            })
            continue

        dominant_smells = ev.response_smells.most_common(4)
        dominant_layers = ev.layers.most_common(3)
        weakest = ev.weakest_dimensions.most_common(3)

        if complexity >= 18 and ev.low_rate >= 0.35:
            actions.append({
                "action": "split_state",
                "state": name,
                "confidence": "medium",
                "reason": "State is complex and has repeated low-scoring turns; create explicit subgoals before changing behavior.",
                "suggested_subgoals": suggest_subgoals(name, ev, summary),
                "metrics": _metrics(ev, complexity),
                "evidence": _compact_evidence(ev),
            })
        elif dominant_smells:
            actions.append({
                "action": "add_guard",
                "state": name,
                "confidence": "medium",
                "reason": "Repeated response smell suggests deterministic validation is safer than prompt bloat.",
                "guards": [smell for smell, _ in dominant_smells],
                "metrics": _metrics(ev, complexity),
                "evidence": _compact_evidence(ev),
            })
        elif ev.low_rate >= 0.3 or ev.avg_score < 6.2:
            actions.append({
                "action": "refine_state",
                "state": name,
                "confidence": "medium",
                "reason": "State has weak average score or repeated low-scoring examples.",
                "focus": {
                    "weakest_dimensions": weakest,
                    "failure_layers": dominant_layers,
                    "issue_terms": ev.issue_terms.most_common(8),
                },
                "metrics": _metrics(ev, complexity),
                "evidence": _compact_evidence(ev),
            })
        else:
            actions.append({
                "action": "skip",
                "state": name,
                "confidence": "medium",
                "reason": "No high-confidence state edit recommended from current evidence.",
                "metrics": _metrics(ev, complexity),
            })

    actions.extend(recommend_merges(evidence))
    return actions


def suggest_subgoals(state_name: str, ev: StateEvidence, summary: dict[str, Any]) -> list[dict[str, str]]:
    name = state_name.upper()
    required = summary.get("required_output_slots") or []
    facts = set(ev.observed_facts)
    smells = set(ev.response_smells)
    subgoals: list[dict[str, str]] = []

    if required:
        subgoals.append({
            "id": "capture_stated_slots",
            "goal": "Extract every required slot the caller already stated in this turn before asking follow-up questions.",
        })
        subgoals.append({
            "id": "ask_next_missing_slot",
            "goal": "Ask for exactly one still-missing required slot and never re-ask for a known value.",
        })
    if "urgency" in facts or "missed_urgency" in smells or "PROBLEM" in name:
        subgoals.append({
            "id": "classify_urgency",
            "goal": "Detect emergency or ASAP language and preserve urgency in the next response and transition.",
        })
    if "address" in facts or "phone" in facts or any(s.startswith("reasked_") for s in smells):
        subgoals.append({
            "id": "acknowledge_contact_facts",
            "goal": "Acknowledge newly supplied contact facts and do not ask for the same fact again.",
        })
    if "decline" in facts or "missed_decline" in smells:
        subgoals.append({
            "id": "detect_decline_or_pause",
            "goal": "Stop scheduling when the caller declines service, chooses DIY, or asks to pause.",
        })
    if "CONFIRM" in name or "FINALIZE" in name:
        subgoals.append({
            "id": "protect_external_write",
            "goal": "Set confirmation only after explicit agreement to a complete readback with name, service, address, and time.",
        })

    seen: set[str] = set()
    unique: list[dict[str, str]] = []
    for item in subgoals:
        if item["id"] not in seen:
            unique.append(item)
            seen.add(item["id"])
    return unique or [{"id": "state_contract", "goal": "Make the state goal and transition contract measurable."}]


def recommend_merges(evidence: dict[str, StateEvidence]) -> list[dict[str, Any]]:
    pair_counts: Counter[tuple[str, str]] = Counter()
    outgoing_counts: Counter[str] = Counter()
    for source, ev in evidence.items():
        for target, count in ev.next_states.items():
            pair_counts[(source, target)] += count
            outgoing_counts[source] += count

    actions: list[dict[str, Any]] = []
    for (source, target), count in pair_counts.most_common():
        if source == target or source in {"?", "UNKNOWN"} or target in {"?", "UNKNOWN"}:
            continue
        total = outgoing_counts[source]
        if total < MERGE_MIN_PAIR_COUNT:
            continue
        rate = count / total if total else 0.0
        if rate < MERGE_MIN_PAIR_RATE:
            continue
        if any(s in f"{source} {target}".upper() for s in ("BOOKED", "ESCALATION")):
            continue
        actions.append({
            "action": "merge_states",
            "states": [source, target],
            "confidence": "low",
            "reason": "These states appear as a stable adjacent pair. Validate whether the boundary adds value or just extra turns.",
            "metrics": {"pair_count": count, "source_outgoing_count": total, "pair_rate": round(rate, 3)},
            "validation_warning": "Merge only if golden paths improve and no safety/write boundary is crossed.",
        })
    return actions


def _metrics(ev: StateEvidence, complexity: int) -> dict[str, Any]:
    return {
        "turns": ev.turns,
        "avg_score": round(ev.avg_score, 3),
        "low_score_rate": round(ev.low_rate, 3),
        "complexity": complexity,
        "observed_facts": ev.observed_facts.most_common(),
        "response_smells": ev.response_smells.most_common(),
    }


def _compact_evidence(ev: StateEvidence) -> dict[str, Any]:
    return {
        "weakest_dimensions": ev.weakest_dimensions.most_common(5),
        "failure_layers": ev.layers.most_common(5),
        "issue_terms": ev.issue_terms.most_common(10),
        "examples": ev.examples,
    }


def build_candidate_flow(flow: dict[str, Any], actions: list[dict[str, Any]]) -> dict[str, Any]:
    """Return a candidate YAML structure with subgoal annotations.

    Structural split/merge is deliberately represented as metadata first.  The
    next promotion step can turn accepted metadata into real graph edits.
    """
    candidate = copy.deepcopy(flow)
    candidate.setdefault("state_evolution", {})
    candidate["state_evolution"]["generated_at"] = datetime.now(timezone.utc).isoformat()
    candidate["state_evolution"]["mode"] = "analysis_only_candidate"
    candidate["state_evolution"]["actions"] = actions

    states = candidate.get("states") or {}
    for action in actions:
        if action.get("action") != "split_state":
            continue
        state_name = action.get("state")
        if state_name not in states:
            continue
        states[state_name]["subgoals"] = action.get("suggested_subgoals") or []
        notes = states[state_name].setdefault("evolution_notes", [])
        notes.append("Candidate split: measure these subgoals before graph-level mutation.")
    return candidate


def analyze(flow_path: Path, passes_dir: Path, output_dir: Path | None = None) -> dict[str, Any]:
    flow = load_yaml(flow_path)
    turns = iter_turns_from_passes(passes_dir)
    evidence = build_state_evidence(turns)
    actions = recommend_state_actions(flow, evidence)
    report = {
        "flow_path": str(flow_path),
        "passes_dir": str(passes_dir),
        "turns_loaded": len(turns),
        "states_with_evidence": sorted(evidence),
        "actions": actions,
    }

    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "state_evolution_report.json").write_text(json.dumps(report, indent=2))
        candidate = build_candidate_flow(flow, actions)
        (output_dir / f"{flow_path.stem}.candidate.yaml").write_text(
            yaml.safe_dump(candidate, sort_keys=False, allow_unicode=False)
        )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analyze state-level evolution opportunities.")
    parser.add_argument("--flow", type=Path, default=Path("phone_agent/flows/booking.yaml"))
    parser.add_argument("--passes", type=Path, default=Path("data/passes"))
    parser.add_argument("--out", type=Path, default=Path("data/state_evolution/latest"))
    parser.add_argument("--json", action="store_true", help="Print full JSON report.")
    args = parser.parse_args(argv)

    report = analyze(args.flow, args.passes, args.out)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"loaded {report['turns_loaded']} scored turns")
        print(f"wrote {args.out / 'state_evolution_report.json'}")
        for action in report["actions"]:
            subject = action.get("state") or " + ".join(action.get("states", []))
            print(f"{action['action']:>14}  {subject:<36} {action.get('confidence', '')}  {action.get('reason', '')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
