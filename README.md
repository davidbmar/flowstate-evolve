# flowstate-evolve

**Graph and data improvement over time for Flowstate workflows.**

`flowstate-evolve` is the evolution and visibility layer for
[`flowstate`](https://github.com/davidbmar/flowstate). It turns scored workflow
traces into state-level evidence, evidence into candidate graph/data changes,
and candidate changes into auditable old-vs-new reports.

The first reference app is
[`phone-agent-scheduler`](https://github.com/davidbmar/phone-agent-scheduler).

## The Three Repos

```text
github.com/davidbmar/flowstate
  Core runtime.
  Loads YAML flows, executes state transitions, routes model/tool calls.

github.com/davidbmar/phone-agent-scheduler
  Reference app and baseline.
  Runs the real phone/chat scheduling agent and produces evaluation data.

github.com/davidbmar/flowstate-evolve
  This repo.
  Analyzes Flowstate graphs and evaluation traces over time.
```

Local paths used during development:

```text
~/src/flowstate
~/src/phone-agent-scheduler
~/src/flowstate-evolve
~/src/flow2stateEvolution/phone-agent-scheduler  # scratch/prototype copy
```

## How They Work Together

```text
                  ┌────────────────────────────┐
                  │ flowstate                  │
                  │ core YAML + runtime engine │
                  └─────────────┬──────────────┘
                                │ imported by
                                ▼
┌──────────────────────────────────────────────────────────┐
│ phone-agent-scheduler                                    │
│ reference voice/chat app, real calls, pass JSON, metrics  │
└─────────────┬────────────────────────────────────────────┘
              │ exports scored trajectories
              ▼
┌──────────────────────────────────────────────────────────┐
│ flowstate-evolve                                         │
│ graph analysis, state evidence, old/new reports, judges   │
└─────────────┬────────────────────────────────────────────┘
              │ writes candidate reports, not auto-promotes
              ▼
        human promotion gate
```

## What This Package Does

- Builds a graph model from Flowstate workflows.
- Loads scored pass data from a reference app.
- Groups evidence by state and transition.
- Finds repeated failures and regressions.
- Recommends actions such as `refine_state`, `add_guard`, `split_state`, and
  `merge_states`.
- Compares baseline vs candidate runs.
- Produces reports that show exact old/new wording and score movement.

## What It Does Not Do

- It does not run phone calls.
- It does not own Telnyx, STT, TTS, calendar, or SMS.
- It does not auto-promote candidate graph changes.
- It does not let one model grade its own work.

## Install For Local Development

```bash
cd ~/src/flowstate-evolve
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m pytest -q
```

The install puts a `flowstate-evolve` script on the venv `$PATH` with three
subcommands:

```bash
.venv/bin/flowstate-evolve --help
.venv/bin/flowstate-evolve analyze --help
.venv/bin/flowstate-evolve import-phone-pass --help
.venv/bin/flowstate-evolve compare --help
```

## Repository Layout

```text
flowstate-evolve/
├── src/flowstate_evolve/        # importable Python package
│   ├── __init__.py              # public API — analyze, compare_passes, …
│   ├── analyzer.py              # state-level evidence + action recommender
│   ├── compare.py               # old-vs-new pass scorecard diff
│   ├── evidence.py              # normalized JSONL evidence contract
│   └── cli.py                   # argparse entry point → `flowstate-evolve`
├── tests/                       # pytest — run with `pytest -q`
│   ├── test_analyzer.py         # fact tags, response smells, action recs
│   └── test_compare.py          # metric rows + direction-aware verdicts
├── docs/                        # design docs for humans and coding agents
│   ├── agent-brief.md           # implementation brief for Claude / Codex
│   ├── repo-map.md              # which repo does which job
│   ├── packaging-plan.md        # extraction roadmap from the prototype
│   └── case-studies.md          # real before/after evaluation deltas
├── dashboard/                   # static HTML viewer prototype
│   └── state_evolution.html     # open directly in a browser, no build step
├── examples/                    # reference data (placeholder — see Status)
├── scripts/                     # developer CLIs (placeholder — see Status)
├── LICENSE                      # MIT
├── pyproject.toml               # PEP-621, src-layout, pytest config
└── README.md                    # this file
```

## Analyze A Workflow

Pipe a flowstate YAML + normalized scored evidence through
the analyzer. It produces a `state_evolution_report.json` and a candidate
YAML (`<flow>.candidate.yaml`) with `state_evolution:` metadata annotating
the recommended refine/guard/split/merge actions.

For phone scheduler runs, first normalize a pass file:

```bash
flowstate-evolve import-phone-pass \
  --pass ~/src/phone-agent-scheduler/data/passes/pass_028.json \
  --out /tmp/pass_028.evidence.jsonl
```

Then analyze that generic evidence file:

```bash
flowstate-evolve analyze \
  --flow <path-to-flow.yaml> \
  --evidence /tmp/pass_028.evidence.jsonl \
  --out /tmp/flowstate-evolve-report
```

The report never mutates the live flow — it's up to a human (or a
downstream promotion gate) to decide whether to promote any action.

For backwards compatibility while extracting the prototype, `analyze` can also
read a directory of phone scheduler `pass_*.json` files directly:

```bash
flowstate-evolve analyze \
  --flow ~/src/flow2stateEvolution/phone-agent-scheduler/workflows/hybrid_scheduling.json \
  --passes ~/src/flow2stateEvolution/phone-agent-scheduler/data/passes \
  --out /tmp/flowstate-evolve-report
```

## Compare Old vs New

```bash
flowstate-evolve compare \
  --old <old-pass.json> \
  --new <new-pass.json>
```

Or against the prototype data:

```bash
flowstate-evolve compare \
  --old ~/src/phone-agent-scheduler/data/passes/pass_028.json \
  --new ~/src/flow2stateEvolution/phone-agent-scheduler/data/passes/pass_028.json
```

Example result from the prototype:

```text
avg_score: +5.1%
address_confirmation: +0.130
repeat_back_fidelity: +0.330
model failures: -20
prompt failures: -2
FSM failures: flat
```

Decision from that run:

```text
Hold. Quality improved, but FSM failures stayed flat and address regressions
remain. Do not promote yet.
```

## Agent Control

This repo is intended to be operable by Codex, Claude Code, or another coding
agent through a dedicated skill.

Agent rule:

```text
Analyze and report freely. Generate candidates freely. Never promote a
candidate graph change into a production app without explicit approval.
```

See:

```text
docs/agent-brief.md
docs/repo-map.md
docs/packaging-plan.md
```

## Status

This repo is the extraction target for the working prototype currently in:

```text
~/src/flow2stateEvolution/phone-agent-scheduler
```

The initial package exposes:

```text
flowstate-evolve analyze
flowstate-evolve compare
```

Next steps:

1. normalize phone pass JSON into generic evidence JSONL
2. add graph export JSON/Mermaid/DOT/HTML
3. add report generation
4. add judge committee interfaces
5. add a skill for Codex/Claude operation
