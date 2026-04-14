# Repo Map

This document tells Claude Code, Codex, and humans which repo to use for which
job.

## Canonical GitHub Repos

### `davidbmar/flowstate`

Remote:

```text
https://github.com/davidbmar/flowstate.git
```

Local:

```text
~/src/flowstate
```

Role:

```text
Core declarative FSM runtime.
```

Use this repo when changing:

- YAML schema
- core dataclasses
- loader
- validator
- transition selection
- `step()` runtime
- adapters
- tool registry
- core docs/examples

Do not add phone-agent-specific code here.

### `davidbmar/phone-agent-scheduler`

Remote:

```text
https://github.com/davidbmar/phone-agent-scheduler.git
```

Local:

```text
~/src/phone-agent-scheduler
```

Role:

```text
Reference app and baseline.
```

Use this repo when changing:

- real scheduling app
- Telnyx phone integration
- STT/TTS
- calendar/SMS
- business dashboards
- production call handling
- real evaluation scenarios

Treat this as the baseline for old-vs-new comparison unless the user explicitly
asks to modify production behavior.

### `davidbmar/flowstate-evolve`

Target remote:

```text
https://github.com/davidbmar/flowstate-evolve.git
```

Local:

```text
~/src/flowstate-evolve
```

Role:

```text
Graph and data improvement over time for Flowstate workflows.
```

Use this repo when changing:

- state evidence analysis
- workflow graph export
- old-vs-new comparison
- nightly reports
- judge committee logic
- candidate graph mutation generation
- state-evolution UI/reporting
- agent skill docs

## Scratch/Prototype Repo

### `~/src/flow2stateEvolution/phone-agent-scheduler`

This is not the final product repo. It is the working experiment copy where the
first prototype was proven.

It contains:

- evolved phone scheduler copy
- state-evolution analyzer prototype
- state-evolution HTML page
- pass 028 comparison artifacts
- first evolved FSM guards

Use it for reference while extracting code into `~/src/flowstate-evolve`.

Do not treat it as canonical long-term.

## Dependency Direction

Correct direction:

```text
phone-agent-scheduler -> flowstate
phone-agent-scheduler -> flowstate-evolve  # optional/dev/eval dependency
flowstate-evolve -> flowstate              # graph loading/schema awareness
```

Incorrect direction:

```text
flowstate -> phone-agent-scheduler
flowstate -> flowstate-evolve
flowstate-evolve -> phone-agent-scheduler production internals
```

`flowstate-evolve` may have importers for phone scheduler pass files, but those
should be adapters around data, not deep dependencies on the app runtime.

## Mental Model

```text
flowstate
  "How does the graph run?"

phone-agent-scheduler
  "What does a real app do with the graph?"

flowstate-evolve
  "Did the graph get better over time, and why?"
```

## Day-To-Day Workflow

Run baseline app:

```bash
cd ~/src/phone-agent-scheduler
PORT=1203 .venv/bin/python -m phone_agent
```

Run candidate app:

```bash
cd ~/src/flow2stateEvolution/phone-agent-scheduler
PORT=1204 .venv/bin/python -m phone_agent
```

Analyze from the package:

```bash
cd ~/src/flowstate-evolve
.venv/bin/flowstate-evolve compare \
  --old ~/src/phone-agent-scheduler/data/passes/pass_028.json \
  --new ~/src/flow2stateEvolution/phone-agent-scheduler/data/passes/pass_028.json
```

## Promotion Rule

Only promote a change from candidate into baseline when:

- deterministic safety checks pass
- holdout does not regress
- old-vs-new comparison improves
- judge committee does not find unresolved regressions
- user explicitly approves promotion

No agent should auto-promote graph changes into `~/src/phone-agent-scheduler`.
