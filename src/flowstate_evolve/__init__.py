"""flowstate-evolve.

Graph and data improvement over time for Flowstate workflows.
"""

from flowstate_evolve.analyzer import analyze, build_state_evidence, recommend_state_actions
from flowstate_evolve.compare import compare_passes, load_pass
from flowstate_evolve.evidence import (
    evidence_to_analyzer_turn,
    iter_jsonl,
    load_evidence_turns,
    phone_pass_to_evidence,
    write_jsonl,
)

__version__ = "0.1.0"

__all__ = [
    "analyze",
    "build_state_evidence",
    "recommend_state_actions",
    "compare_passes",
    "load_pass",
    "evidence_to_analyzer_turn",
    "iter_jsonl",
    "load_evidence_turns",
    "phone_pass_to_evidence",
    "write_jsonl",
]
