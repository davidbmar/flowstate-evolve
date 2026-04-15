"""Tests for normalized evidence import/export."""

from __future__ import annotations

import json

from flowstate_evolve.evidence import (
    evidence_to_analyzer_turn,
    iter_jsonl,
    phone_pass_to_evidence,
    write_jsonl,
)


def test_phone_pass_to_evidence_records_turns(tmp_path):
    pass_path = tmp_path / "pass_028.json"
    pass_path.write_text(json.dumps({
        "pass_number": 28,
        "calls": [{
            "conversation_id": "c1",
            "training_id": "case-1",
            "scenario": {"kind": "emergency"},
            "turns": [
                {
                    "turn_number": 1,
                    "state": "COLLECT_PROBLEM",
                    "caller_said": "Water is flooding at 123 Main Street",
                    "agent_said": "Can you please give me your service address?",
                    "scores": {"address_confirmation": 8},
                    "overall": 7.5,
                    "issues": [],
                },
                {
                    "turn_number": 2,
                    "state": "COLLECT_CONTACT",
                    "caller_said": "My number is 512-555-1212",
                    "agent_said": "Thanks. What time works?",
                    "scores": {"address_confirmation": 6},
                    "overall": 6.0,
                    "issues": [],
                },
            ],
        }],
    }))

    records = phone_pass_to_evidence(pass_path, flow_id="test_flow")

    assert len(records) == 2
    assert records[0]["schema_version"] == 1
    assert records[0]["flow_id"] == "test_flow"
    assert records[0]["state"] == "COLLECT_PROBLEM"
    assert records[1]["transition"]["from"] == "COLLECT_PROBLEM"
    assert records[1]["transition"]["to"] == "COLLECT_CONTACT"


def test_write_jsonl_round_trips_records(tmp_path):
    out = tmp_path / "evidence.jsonl"
    records = [{"schema_version": 1, "state": "A"}, {"schema_version": 1, "state": "B"}]

    assert write_jsonl(records, out) == 2
    assert list(iter_jsonl(out)) == records


def test_evidence_to_analyzer_turn_maps_core_fields():
    turn = evidence_to_analyzer_turn({
        "pass_number": 28,
        "conversation_id": "c1",
        "case_id": "case-1",
        "scenario": {"kind": "normal"},
        "turn_number": 3,
        "state": "CONFIRM",
        "caller": "yes",
        "assistant": "Booked.",
        "scores": {"naturalness": 7},
        "overall": 7,
        "issues": [{"layer": "model", "description": "Too terse"}],
        "metadata": {"response_source": "fsm", "duration_ms": 12},
        "transition": {"from": "COLLECT"},
    })

    assert turn["caller_said"] == "yes"
    assert turn["agent_said"] == "Booked."
    assert turn["state"] == "CONFIRM"
    assert turn["_previous_state"] == "COLLECT"
    assert turn["_pass_number"] == 28
