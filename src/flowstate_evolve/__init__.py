"""flowstate-evolve.

Graph and data improvement over time for Flowstate workflows.
"""

from flowstate_evolve.analyzer import analyze, build_state_evidence, recommend_state_actions
from flowstate_evolve.compare import compare_passes, load_pass

__version__ = "0.1.0"

__all__ = [
    "analyze",
    "build_state_evidence",
    "recommend_state_actions",
    "compare_passes",
    "load_pass",
]
