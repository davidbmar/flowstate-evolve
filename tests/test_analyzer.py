"""Tests for the analyzer module — evidence building + action recommendation."""

from __future__ import annotations

import json

import pytest

from flowstate_evolve.analyzer import (
    build_state_evidence,
    recommend_merges,
    recommend_state_actions,
    _fact_tags,
    _response_smells,
)


# ── Fact tag detection ──────────────────────────────────────


class TestFactTags:
    def test_detects_phone(self):
        assert "phone" in _fact_tags("call me at 512-555-1234")

    def test_detects_address(self):
        assert "address" in _fact_tags("I'm at 123 Main Street")

    def test_detects_name(self):
        assert "name" in _fact_tags("my name is John Smith")

    def test_detects_time(self):
        assert "time" in _fact_tags("tomorrow at 3pm")

    def test_detects_urgency(self):
        assert "urgency" in _fact_tags("this is an emergency, water is flooding")

    def test_detects_decline(self):
        assert "decline" in _fact_tags("never mind, we'll handle it ourselves")

    def test_detects_confirmation_language(self):
        assert "confirmation_language" in _fact_tags("yes go ahead, book it")

    def test_detects_ambiguous_time(self):
        assert "ambiguous_time" in _fact_tags("as soon as possible")

    def test_no_tags_on_neutral_text(self):
        assert _fact_tags("hello there") == set()


# ── Response smell detection ────────────────────────────────


class TestResponseSmells:
    def test_reasked_phone(self):
        caller = "my number is 512-555-1234"
        agent = "What's your phone number?"
        assert "reasked_phone" in _response_smells(caller, agent)

    def test_missed_urgency(self):
        caller = "this is an emergency"
        agent = "Okay, let me get your name."
        assert "missed_urgency" in _response_smells(caller, agent)

    def test_missed_decline(self):
        caller = "never mind, we'll try that ourselves"
        agent = "What time works for your appointment?"
        assert "missed_decline" in _response_smells(caller, agent)

    def test_accepted_ambiguous_time(self):
        caller = "as soon as possible"
        agent = "Great, I've got you scheduled."
        assert "accepted_ambiguous_time" in _response_smells(caller, agent)


# ── State evidence aggregation ──────────────────────────────


def _turn(state, score, caller="hi", agent="hi there", conv="c1", issues=None, scores=None):
    return {
        "state": state,
        "overall": score,
        "caller_said": caller,
        "agent_said": agent,
        "issues": issues or [],
        "scores": scores or {"address_confirmation": score, "naturalness": score},
        "_conversation_id": conv,
    }


class TestBuildStateEvidence:
    def test_counts_turns_per_state(self):
        turns = [_turn("GREETING", 8), _turn("GREETING", 6), _turn("COLLECT", 5)]
        ev = build_state_evidence(turns)
        assert ev["GREETING"].turns == 2
        assert ev["COLLECT"].turns == 1

    def test_low_rate_threshold(self):
        # LOW_SCORE_THRESHOLD = 5.0, so 4 counts as low, 5 does not
        turns = [_turn("S", 4), _turn("S", 4), _turn("S", 8)]
        ev = build_state_evidence(turns)["S"]
        assert ev.low_turns == 2
        assert ev.low_rate == pytest.approx(2 / 3)

    def test_tracks_next_state_transitions(self):
        turns = [
            _turn("A", 8, conv="c1"),
            _turn("B", 8, conv="c1"),
            _turn("A", 8, conv="c2"),
            _turn("B", 8, conv="c2"),
        ]
        ev = build_state_evidence(turns)
        assert ev["A"].next_states["B"] == 2

    def test_captures_low_score_examples(self):
        turns = [_turn("S", 3, caller="help me", agent="sorry")]
        ev = build_state_evidence(turns)["S"]
        assert len(ev.examples) == 1
        assert ev.examples[0]["score"] == 3


# ── Action recommendation ───────────────────────────────────


_SIMPLE_FLOW = {
    "states": {
        "GREETING": {
            "goal": "Greet the caller",
            "enter_prompt": "Hi there, how can I help?",
            "transitions": [{"to": "COLLECT"}],
        },
        "COLLECT": {
            "goal": "Collect required info",
            "required_output_slots": ["name", "phone", "address", "service"],
            "turn_prompt": (
                "PRIORITY: extract every slot the caller mentioned. "
                "RULES: never re-ask known slots. CRITICAL: preserve urgency. "
                "OFF-TOPIC: ignore. ESCALATION: if caller asks for human."
            ),
            "transitions": [
                {"to": "CONFIRM"},
                {"to": "COLLECT"},
                {"to": "ESCALATE"},
            ],
            "on_enter_tools": ["lookup_contact"],
        },
    }
}


class TestRecommendStateActions:
    def test_skip_on_no_evidence(self):
        actions = recommend_state_actions(_SIMPLE_FLOW, evidence={})
        greeting = [a for a in actions if a.get("state") == "GREETING"][0]
        assert greeting["action"] == "skip"
        assert greeting["confidence"] == "low"

    def test_add_guard_on_dominant_smell(self):
        # 3 turns in COLLECT where agent re-asks phone — smell dominates
        turns = [
            _turn("COLLECT", 5,
                  caller="my number is 512-555-1234",
                  agent="What's your phone number?")
            for _ in range(3)
        ]
        ev = build_state_evidence(turns)
        actions = recommend_state_actions(_SIMPLE_FLOW, ev)
        collect_action = [a for a in actions if a.get("state") == "COLLECT"][0]
        assert collect_action["action"] == "add_guard"
        assert "reasked_phone" in collect_action["guards"]

    def test_split_state_on_complexity_plus_low_rate(self):
        # COLLECT has high complexity (4 slots × 4 + 3 transitions × 2 + 1 tool × 3 + 6 rule keywords = 31)
        # Drive its low_rate to 0.5 (well above 0.35)
        turns = [_turn("COLLECT", 3) for _ in range(4)] + [_turn("COLLECT", 8) for _ in range(4)]
        ev = build_state_evidence(turns)
        actions = recommend_state_actions(_SIMPLE_FLOW, ev)
        collect_action = [a for a in actions if a.get("state") == "COLLECT"][0]
        assert collect_action["action"] == "split_state"
        assert "suggested_subgoals" in collect_action

    def test_refine_state_on_weak_average(self):
        # Low-complexity state (GREETING: 0 slots + 1 transition × 2 + 0 tools + 0 rule keywords = 2)
        # with avg_score 4.0 → refine_state
        turns = [_turn("GREETING", 4) for _ in range(3)]
        ev = build_state_evidence(turns)
        actions = recommend_state_actions(_SIMPLE_FLOW, ev)
        greet_action = [a for a in actions if a.get("state") == "GREETING"][0]
        assert greet_action["action"] == "refine_state"


# ── Merge recommendation ────────────────────────────────────


class TestRecommendMerges:
    def test_recommends_merge_on_stable_adjacent_pair(self):
        # A → B fires 5 times, A → C fires 0 times → rate 1.0, count 5
        from collections import Counter
        from flowstate_evolve.analyzer import StateEvidence

        ev = {
            "A": StateEvidence(state="A", next_states=Counter({"B": 5})),
            "B": StateEvidence(state="B"),
        }
        actions = recommend_merges(ev)
        assert any(a["action"] == "merge_states" for a in actions)

    def test_no_merge_when_pair_count_too_low(self):
        from collections import Counter
        from flowstate_evolve.analyzer import StateEvidence

        ev = {
            "A": StateEvidence(state="A", next_states=Counter({"B": 2})),  # below MERGE_MIN_PAIR_COUNT=4
            "B": StateEvidence(state="B"),
        }
        assert recommend_merges(ev) == []

    def test_no_merge_across_terminal_boundary(self):
        # BOOKED / ESCALATION are skipped even with stable pairs
        from collections import Counter
        from flowstate_evolve.analyzer import StateEvidence

        ev = {
            "A": StateEvidence(state="A", next_states=Counter({"BOOKED": 5})),
            "BOOKED": StateEvidence(state="BOOKED"),
        }
        assert recommend_merges(ev) == []
