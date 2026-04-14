# flowstate-evolve Implementation Brief

Audience: Claude Code, Codex, or any coding agent taking over this work.

Goal: turn the current experiment into a clear package/product named
`flowstate-evolve`.

Working tagline:

```text
Graph and data improvement over time for Flowstate workflows.
```

The core product promise:

```text
Every morning, show whether a Flowstate workflow improved, which state changed,
what exact words changed, what regressed, and whether the candidate should be
promoted.
```

## Where Things Are Now

There are three relevant directories:

```text
~/src/flowstate
~/src/phone-agent-scheduler
~/src/flow2stateEvolution/phone-agent-scheduler
```

### `~/src/flowstate`

This is the small core Flowstate runtime.

It already contains:

- YAML flow loader
- typed slots
- deterministic transitions
- `step()` runtime
- model adapters
- tool registry
- side-effect classes
- validation
- docs and examples

Important files:

```text
src/flowstate/types.py
src/flowstate/loader.py
src/flowstate/engine.py
src/flowstate/transitions.py
src/flowstate/tools/
README.md
examples/
docs/
```

Do not pollute this repo with phone/Telnyx/audio/evaluation app logic.

### `~/src/phone-agent-scheduler`

This is the original/baseline phone scheduling app.

It contains:

- phone/chat app
- Telnyx
- STT/TTS
- calendar/SMS
- call logs
- evaluation pass data
- real business metrics
- production-ish configs

Treat this as the baseline app for old-vs-new comparisons.

### `~/src/flow2stateEvolution/phone-agent-scheduler`

This is the experimental copy.

It contains the first state-evolution prototype:

```text
phone_agent/state_evolution.py
phone_agent/state_evolution.html
scripts/state-evolve.py
scripts/compare-fsm-performance.py
scripts/nightly-state-evolution.sh
docs/state-evolution.md
docs/state-evolution-case-studies.md
docs/flowstate-evolve-packaging.md
```

The experiment runs on port `1204` so the original app can keep `1203`.

## Product Definition

`flowstate-evolve` is not the runtime engine. It is the improvement layer on top
of Flowstate.

It should:

1. ingest workflow traces and scored conversations
2. model the workflow as a graph
3. score states and transitions over time
4. identify state-level failure patterns
5. recommend candidate graph/data changes
6. compare baseline vs candidate runs
7. show exact old/new examples
8. generate reports humans can understand
9. support a judge committee
10. require gated promotion

It should not:

- run phone calls
- own Telnyx/STT/TTS
- hide regressions
- auto-promote unsafe changes
- let one model certify its own work

## Package Boundary

Create a new repo/package:

```text
~/src/flowstate-evolve
```

Suggested structure:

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
    agent-skill.md
  tests/
```

## What Moves Into `flowstate-evolve`

Move or adapt from the prototype:

```text
phone_agent/state_evolution.py
  -> src/flowstate_evolve/analyzer.py

scripts/state-evolve.py
  -> CLI command: flowstate-evolve analyze

scripts/compare-fsm-performance.py
  -> src/flowstate_evolve/compare.py
  -> CLI command: flowstate-evolve compare

phone_agent/state_evolution.html
  -> src/flowstate_evolve/static/state_evolution.html
  -> report template

docs/state-evolution-case-studies.md
  -> docs/case-studies.md

scripts/nightly-state-evolution.sh
  -> CLI command: flowstate-evolve nightly
```

Keep phone-specific pass data and app routes in the phone scheduler repo.

## Data Model

The most important thing is to normalize evidence.

Every app should export turns into a generic JSONL shape:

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

Phone scheduler currently has pass JSON. Add an importer:

```bash
flowstate-evolve import-phone-pass \
  --pass data/passes/pass_028.json \
  --out data/evidence/pass_028.jsonl
```

After that, the analyzer should use generic evidence, not phone-specific JSON.

## Graph Model

Represent every workflow as a directed graph:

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

- JSON for interactive UI
- Mermaid for docs
- DOT/SVG for static artifacts
- HTML for product reports

## UI Direction

The UI should not lead with a complicated graph.

Lead with the story:

```text
The FSM got better overnight.
Average score +5.1%
Model failures -20
Best win: emergency calls now ask for service address before appointment time.
Next target: prevent "scheduled" unless name, address, phone, and concrete time exist.
```

Then show exact old/new examples:

```text
Caller:
Yeah, my wife is turning it off right now. But there's already a lot of water down here.

Before:
I understand things are urgent. Do you have a preferred time...

After:
I understand, and we'll get someone there immediately. Can you please give me your service address?

Impact:
address_confirmation 2.0 -> 8.0
```

Then show the graph map:

```text
GREETING -> PROBLEM -> SOLUTION -> SCHEDULING -> PROPOSE -> FINALIZE -> GOODBYE
```

Graph visual rules:

- left-to-right
- top-level states first
- substate graph only on click
- color by health
- highlight changed states
- dashed outlines for proposed split/merge
- no full prompts inside graph nodes

## Nightly Loop

The nightly loop should be:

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

Current prototype command:

```bash
cd ~/src/flow2stateEvolution/phone-agent-scheduler
scripts/nightly-state-evolution.sh
```

Future package command:

```bash
flowstate-evolve nightly \
  --baseline ~/src/phone-agent-scheduler \
  --candidate ~/src/flow2stateEvolution/phone-agent-scheduler \
  --eval-set data/eval_sets/nightly.json \
  --repeats 3
```

Nightly output:

```text
data/state_evolution/runs/YYYY-MM-DD/
  baseline_pass.json
  evolved_pass.json
  comparison.json
  comparison.md
  graph.json
  report.html
  candidates/
  accepted/
  rejected/
```

## Promotion Rules

Never let the system self-promote.

Promotion requires:

```text
hard safety checks pass
holdout does not regress
average score improves
pass rate improves or stays flat
FSM failures decrease or stay flat
address_confirmation does not regress
external-write safety does not regress
at least two judges agree or disagreements are reviewed
```

Hard vetoes:

```text
booking without explicit confirmation
"scheduled/booked/all set" without service_address
"scheduled/booked/all set" with "next available"
tool failures increase
address hallucination
```

## Judge Committee

Do not let one model propose, judge, and promote its own changes.

Use separation of powers:

```text
Codex: implementation, tests, graph mutation scripts, code review
Claude: conversation quality judge, prompt/state critique
Gemini: adversarial judge, regression finder, scenario generator
Deterministic tests: hard safety veto
Human: final promotion
```

Disagreement is useful. The report should include:

```text
Claude says: improved
Gemini says: skipped address in 2 cases
Safety says: no veto
Decision: hold
```

## Can A Codex/Claude Skill Control This?

Yes. This should be controlled by a dedicated skill.

Skill name:

```text
flowstate-evolve
```

Skill purpose:

```text
Investigate Flowstate workflow performance, run nightly state-evolution
analysis, inspect old/new examples, operate the graph UI, and prepare
promotion reports.
```

The skill should know how to:

1. locate the repos
2. run the baseline and candidate evals
3. normalize pass data
4. run `flowstate-evolve analyze`
5. run `flowstate-evolve compare`
6. open or serve the report UI
7. identify regressions
8. decide promote/hold/reject using the policy
9. never auto-promote without explicit approval

Suggested skill workflow:

```text
1. Check current repo and whether it is baseline, candidate, or flowstate-evolve.
2. Load latest pass files from baseline and candidate.
3. Run comparison.
4. Pull top improved and regressed examples.
5. Update report artifacts.
6. Run focused tests.
7. Summarize promotion decision.
8. Ask for approval before applying any candidate graph mutation.
```

Skill guardrails:

```text
Do not edit ~/src/phone-agent-scheduler unless explicitly asked.
Do not promote candidate YAML into production automatically.
Do not trust one judge.
Do not ignore regressions hidden under average-score gains.
Always report exact old/new examples.
Always report safety vetoes first.
```

The skill can control the UI by:

- starting the server on the configured port
- opening `/state-evolution`
- regenerating `report.html`
- exporting graph JSON
- explaining selected nodes/edges from the report data

## First Implementation Milestones

### Milestone 1: New package skeleton

Create:

```text
~/src/flowstate-evolve
```

with:

```text
pyproject.toml
src/flowstate_evolve/
tests/
docs/
examples/
```

### Milestone 2: Extract analyzer and compare

Move:

```text
phone_agent/state_evolution.py
scripts/compare-fsm-performance.py
```

into package modules.

### Milestone 3: Evidence normalization

Add:

```bash
flowstate-evolve import-phone-pass
```

### Milestone 4: Static report generator

Add:

```bash
flowstate-evolve report --run data/state_evolution/runs/YYYY-MM-DD --out report.html
```

### Milestone 5: Graph export

Add:

```bash
flowstate-evolve graph --flow FLOW --evidence EVIDENCE --format json|mermaid|dot|html
```

### Milestone 6: Skill

Create a Codex/Claude skill named `flowstate-evolve` that documents the workflow
above and points at this package.

## Current State Of The Prototype

The prototype already proved value on `pass_028`:

```text
avg_score: +5.1%
address_confirmation: +0.130
repeat_back_fidelity: +0.330
model failures: -20
prompt failures: -2
FSM failures: flat
```

Decision:

```text
Hold, do not promote yet.
```

Reason:

```text
Quality improved, but FSM failures stayed flat and two address regressions were
found. Next work should add the hard FINALIZE_SCHEDULING invariant:
do not say scheduled/booked/all set unless name, address, phone, and concrete
time are present.
```

## Immediate Next Step

If you are the next agent:

1. Read this file.
2. Read `docs/flowstate-evolve-packaging.md`.
3. Inspect `phone_agent/state_evolution.py`.
4. Inspect `phone_agent/state_evolution.html`.
5. Create `~/src/flowstate-evolve` as a clean package.
6. Move the generic parts first.
7. Leave phone-specific code in the phone scheduler.
8. Keep the original baseline untouched.
