# Design

What llm-dev is made of and where each thing lives. One page; the November design of a request
store and a factory is in `docs/archive/DESIGN-2026-11.md` and was never built.

## Boundary

Projects (StudioPilot, song videos, anything) give llm-dev a spec and a kind of job
(`WORKSHOP.md`) and get commits and a report back. llm-dev holds no project content: no project
paths as defaults, no project cards in git, no project names in the code. Inside llm-dev, which
model does a job is decided in one place (`models.toml` `[roles]`, explained in `docs/ROUTING.md`).

## Parts

| Part | Does | Files |
|---|---|---|
| Workshop | spec -> cards -> code in the project's repo | `WORKSHOP.md`, `bin/batch`, `llmdev/runner.py`, `llmdev/cards.py`, `work/` (untracked) |
| Lab | measures model x engine x harness x settings | `bin/study`, `bin/tokens`, `evals/`, `llmdev/bench.py`, `evals.py`, `lab.py`, `fit.py`, `pull.py` |
| Rules | how cards are written and reviewed, how a model is promoted | `SUPERVISOR.md`, `AGENTS.md`, `docs/ROUTING.md`, `docs/EXPERIMENTS.md` |
| Shared | models, servers, the Mac | `models.toml`, `llmdev/registry.py`, `server.py`, `system.py`, `cli.py`, `bin/llm`, `bin/gpu` |

## One place for each fact

| Fact | Lives in |
|---|---|
| state now, open questions | `CONTEXT.md` (replaced, not appended) |
| which model does which job, and why | `docs/ROUTING.md` |
| every measure, its conditions and verdict | `docs/EXPERIMENTS.md` |
| how to write a card | `SUPERVISOR.md` |
| rules for the local model | `AGENTS.md` |
| how a project asks for work | `WORKSHOP.md` |
| what happened before | `docs/archive/` and git |
