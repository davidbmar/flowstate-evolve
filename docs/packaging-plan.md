# flowstate-evolve Packaging Plan

Working name:

```text
flowstate-evolve
```

Positioning:

```text
Graph and data improvement over time for Flowstate workflows.
```

The goal is to turn the current experiment into a unified package that sits on
top of `flowstate` and uses `phone-agent-scheduler` as the first reference app.

## Current Repo Roles

### `~/src/flowstate`

This should remain the core runtime:

- declarative YAML flow loader
- typed slots
- deterministic transitions
- model adapters
- tool registry
- side-effect classification
- `step()` engine
- validation
- core examples and docs

Keep it small. Do not move phone audio, Telnyx, call logs, or business-specific
evaluation into core `flowstate`.

### `~/src/phone-agent-scheduler`

This is the production/reference consumer:

- real voice/chat scheduling app
- Telnyx, STT, TTS, calendar, SMS, dashboards
- call logs and business metrics
- real pass data
- concrete failure examples

It should consume `flowstate` and optionally consume `flowstate-evolve`.

### `~/src/flow2stateEvolution/phone-agent-scheduler`

This is the prototype that proves `flowstate-evolve`:

- state-evolution analyzer
- old/new comparison script
- nightly state-evolution runner
- state-evolution HTML report
- evolved guard examples
- case studies

## Proposed Unified Shape

Create a new repo:

```text
~/src/flowstate-evolve
```

Package structure:

```text
flowstate-evolve/
  pyproject.toml
  README.md
  src/
    flowstate_evolve/
      __init__.py
      evidence.py
      graph.py
      analyzer.py
      candidates.py
      compare.py
      judges.py
      safety.py
      reports.py
      server.py
      static/
        state_evolution.html
  scripts/
    flowstate-evolve
  examples/
    phone_scheduler/
      README.md
      eval_sets/
      sample_pass_old.json
      sample_pass_new.json
  docs/
    graph-model.md
    nightly-workflow.md
    case-studies.md
    judge-committee.md
  tests/
```

## Package Boundaries

### Belongs in `flowstate`

Core runtime only:

- `Flow`, `State`, `Transition`, `Slot`
- `FlowContext`, `StepResult`
- `load_flow`
- `validate_flow`
- `step`
- model adapters
- tool registry

Optional additions to core:

- observer hooks
- event emission
- graph export primitives if they are runtime-neutral

### Belongs in `flowstate-evolve`

Evolution and visibility:

- state evidence schema
- graph extraction from Flowstate YAML
- scored trajectory ingestion
- state health scoring
- split/merge/refine/guard recommendations
- candidate YAML generation
- old/new pass comparison
- deterministic safety checks
- judge committee interfaces
- HTML/SVG/JSON reports
- nightly runner

### Remains in `phone-agent-scheduler`

Domain application:

- Telnyx phone transport
- STT/TTS
- calendar/SMS integrations
- business dashboards
- production `.env`
- call logs
- domain-specific eval scenarios
- phone-specific guard implementations until generalized

## Clean API

Python API:

```python
from flowstate_evolve import analyze_flow, compare_runs, export_graph

report = analyze_flow(
    flow_path="phone_agent/flows/booking.yaml",
    evidence_path="data/passes",
    output_dir="data/state_evolution/latest",
)

comparison = compare_runs(
    old_path="baseline/pass_028.json",
    new_path="candidate/pass_028.json",
)

graph = export_graph(
    flow_path="workflows/hybrid_scheduling.json",
    metrics_path="data/state_evolution/latest/state_evolution_report.json",
)
```

CLI:

```bash
flowstate-evolve analyze \
  --flow phone_agent/flows/booking.yaml \
  --evidence data/passes \
  --out data/state_evolution/latest

flowstate-evolve compare \
  --old baseline/pass_028.json \
  --new candidate/pass_028.json

flowstate-evolve graph \
  --flow workflows/hybrid_scheduling.json \
  --metrics data/state_evolution/latest/state_evolution_report.json \
  --format html \
  --out reports/state-evolution.html

flowstate-evolve nightly \
  --baseline ~/src/phone-agent-scheduler \
  --candidate ~/src/flow2stateEvolution/phone-agent-scheduler \
  --eval-set data/eval_sets/nightly.json
```

## Data Contracts

The package needs one normalized evidence format. It should not care whether
the evidence came from phone calls, browser chat, tests, or a benchmark.

```json
{
  "run_id": "2026-04-14-pass-028",
  "conversation_id": "web-abc",
  "case_id": "emergency_missing_address_001",
  "turn_number": 2,
  "flow_id": "hybrid_scheduling",
  "state": "INTERNAL_SCHEDULING",
  "substate": "parse_time",
  "caller": "How fast can someone get here?",
  "assistant": "Can you please give me your service address?",
  "slots_before": {},
  "slots_after": {"service_address": null},
  "transition": {
    "from": "INTERNAL_SCHEDULING",
    "to": "FINALIZE_SCHEDULING",
    "reason": "urgent_timing_guard"
  },
  "tools_called": [],
  "scores": {
    "address_confirmation": 8.0,
    "repeat_back_fidelity": 4.0,
    "overall": 6.05
  },
  "issues": [
    {"layer": "model", "description": "Failed to repeat urgency details"}
  ]
}
```

Phone scheduler can export this from its existing pass JSON. Other apps can
write the same format directly.

## Graph Model

`flowstate-evolve` should represent every workflow as a graph:

```json
{
  "nodes": [
    {
      "id": "FINALIZE_SCHEDULING",
      "kind": "state",
      "goal": "Confirm all details and commit the booking",
      "metrics": {
        "avg_score": 3.8,
        "failure_count": 12,
        "dominant_failure": "missing address"
      }
    }
  ],
  "edges": [
    {
      "source": "PROPOSE_SCHEDULING",
      "target": "FINALIZE_SCHEDULING",
      "condition": "slot selected and confirmed",
      "metrics": {
        "count": 38,
        "failure_after_rate": 0.42
      }
    }
  ]
}
```

Export formats:

- JSON for UI
- Mermaid for docs
- DOT/SVG for static reports
- HTML for the product-style report

## Nightly Improvement Loop

Default loop:

```text
collect evidence
normalize trajectories
score states
recommend graph/data changes
generate candidates
run deterministic safety checks
run old-vs-new comparisons
run judge committee
write promotion report
human approves
```

The nightly system should not self-promote.

Promotion rule:

```text
promote only if:
  hard safety checks pass
  holdout does not regress
  average score improves
  pass rate improves or stays flat
  FSM failures decrease or stay flat
  at least two judges agree or disagreements are reviewed
```

## Judge Committee

Interfaces should be model-agnostic:

```text
QualityJudge
SafetyJudge
AdversarialJudge
CodeReviewJudge
```

Suggested defaults:

- deterministic safety judge: code
- quality judge: Claude
- adversarial judge: Gemini
- code review judge: Codex

Do not let one model propose, judge, and promote its own change.

## Migration Plan

### Phase 1: Extract Tooling

Move from prototype:

- `phone_agent/state_evolution.py` -> `flowstate_evolve/analyzer.py`
- `scripts/state-evolve.py` -> CLI command
- `scripts/compare-fsm-performance.py` -> `flowstate_evolve/compare.py`
- `phone_agent/state_evolution.html` -> report template/static asset
- `docs/state-evolution-case-studies.md` -> docs/case-studies.md

Keep phone-specific examples under `examples/phone_scheduler`.

### Phase 2: Normalize Evidence

Add a phone scheduler exporter:

```bash
flowstate-evolve import-phone-pass \
  --pass data/passes/pass_028.json \
  --out data/evidence/pass_028.jsonl
```

Then `flowstate-evolve analyze` should read normalized JSONL, not phone-specific
pass format.

### Phase 3: Graph UI

Build:

```text
flowstate-evolve graph-server
```

or static:

```bash
flowstate-evolve report --out report.html
```

The first UI should be example-card first, graph second:

1. overnight summary
2. old/new examples
3. graph map
4. nightly timeline
5. promotion decision

### Phase 4: Candidate Mutations

Support candidate generation:

- add guard recommendation
- refine prompt recommendation
- annotate subgoals
- propose split state
- propose merge states
- adjust transition

Do not auto-apply to production flows. Write candidates to:

```text
data/state_evolution/runs/<run_id>/candidates/
```

### Phase 5: Phone Scheduler Integration

In `phone-agent-scheduler`, depend on:

```toml
flowstate-evolve = { path = "../flowstate-evolve" }
```

Replace local scripts with wrappers:

```bash
scripts/nightly-state-evolution.sh
scripts/compare-fsm-performance.py
```

that call the package CLI.

## Recommended First Repo README

Headline:

```text
flowstate-evolve
Graph and data improvement over time for Flowstate workflows.
```

Subhead:

```text
Turn state-machine traces into evidence, evidence into candidate graph changes,
and candidate changes into validated improvements.
```

Core promise:

```text
Every morning you can answer:
  Did the workflow get better?
  Which state changed?
  What exact words improved?
  What regressed?
  Should we promote it?
```

## Naming

Use:

```text
flowstate-evolve
```

Not:

```text
flow2stateEvolution
```

`flow2stateEvolution` is a useful scratch workspace. `flowstate-evolve` is the
package/product name.
