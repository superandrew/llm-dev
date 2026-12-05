# Context: where llm-dev stands

Read this first. It holds only the present: what llm-dev is, who does what, the state and what
is open. Replace, do not append: history goes to `docs/archive/HISTORY.md`.
Which model does which job: `docs/ROUTING.md`. Every measure and how far to trust it:
`docs/EXPERIMENTS.md` (a claim without an E-number is a hypothesis).

## What it is

Andrew's engine for having local models write software on his Mac: to save Claude tokens and
put the Mac to work, with no code sent online. Three parts (`DESIGN.md`):

- **Workshop**: a project hands over a spec, llm-dev turns it into cards and code (`WORKSHOP.md`).
- **Lab**: measures model x engine x harness x settings (`bin/study`, `bin/llm bench|eval`).
- **Rules**: how cards are written and runs reviewed (`SUPERVISOR.md`, `AGENTS.md`), how a model
  is promoted (`docs/ROUTING.md`, `docs/EXPERIMENTS.md`).

Projects using it: StudioPilot (`~/code/studiopilot`) and the song videos (song-video skill).
They give a spec and a kind of job, never a model. Andrew prefers usable speed over a smarter
model that is too slow; a faster engine is spent on quality (reasoning on, bigger weights).

## Who does what

| Who | Does |
|---|---|
| Supervisor: Claude, sometimes Codex | turns specs into short cards or writes delicate code itself, launches runs, reviews every diff, reports |
| Local model, by role (`docs/ROUTING.md`) | writes the code of one card through a harness: Aider, OpenCode or Qwen Code |
| Andrew | decides and approves; commits happen on his yes |

Talking to Andrew: the result in one line, then a small table. No walls of text, no card
numbers without saying what they do. Italian or English.

## Machine

MacBook Pro 14", M3 Max, 96 GB unified memory. One model at a time: a coding job may take all
the memory the GPU can use (~83 GB). Every heavy job goes through `bin/gpu run` (`bin/gpu status`
says who holds the Mac). Under long load thermal pressure reaches "heavy" and decode halves:
compare models only from a cool start (`notifyutil -g com.apple.system.thermalpressurelevel` = 0).
Disk 98% full on 5 Dec (40 GB free): free weights before any download, and ask Andrew first.

| Place | What |
|---|---|
| `~/code/llm-dev` | this repo; `runs/` (every run), `state/` (logs, pids), `work/` (projects' cards) are not tracked |
| `~/models/mlx`, `~/models/gguf` | weights; splash drafts in the Hugging Face cache |
| `~/code/studiopilot-local` | sandbox clone where StudioPilot cards run |

## State (5 Dec 2026, 07:10)

- **Night 4-5 Dec done** (E13, E14 in `docs/EXPERIMENTS.md`). With an agent harness every model
  reaches 89/89 on `cron` (18 of 19 runs; one 88). Qwen4 under Aider had median 64. Fastest:
  Qwen4 Unsloth 4-bit + OpenCode, median 399 s (qwen38 + Aider 462 s; qwen38 + agents 1,474-3,068 s).
  E14 did not run: llama.cpp 0.8.0 does not know Qwen4's tokenizer (1.1.0 available, upgrade = ask).
- **Why Qwen4 had looked weaker than Qwen3.8 on design**: our setup, not the model. Aider drops
  reasoning between rounds (F6), uniform 4-bit weights (F3), int8 KV, agents' 32K output cap (F7,
  fixed by card 027). Rule since 4 Dec: a result that contradicts public benchmarks means
  "suspect the setup" (sampling, template and reasoning, quantization, output limits and
  timeouts, harness) before any verdict.
- **Short cards since 4 Dec**: projects give a spec, cards say cause, names and tests, no
  bodies. Measured once (card 027, green in 27 s).
- **Restructuring approved by Andrew on 5 Dec** (below).

## Restructuring

| # | Step | Status |
|---|---|---|
| 1 | Docs: archive the old ones, cut `CONTEXT.md` and `README.md` to the present, one-page `DESIGN.md` | done 5 Dec |
| 2 | Delete dead code (factory, dashboard and TUI, `bin/experiment`, `bootstrap.py`, `cards/`) (the example card is kept as `docs/card-example.md`) and `models.toml` entries without weights | half done 5 Dec: factory, dashboard, `bin/experiment`, `bootstrap.py`, `cards/` gone; TUI and `models.toml` after E15 (runs load the CLI) |
| 3 | Workshop (`docs/REVIEW.md` R1, R2, R5): `bin/batch` general (no StudioPilot defaults, card outside the project's repo, suite from the card's checks, exact run id); distinct outcomes (harness exit, checks, timeout; no card without checks); stray-file check after the checks; `AGENTS.md` without `cards/` | R1 (outcomes, no card without checks, unique run folder) and R2 (stray files after checks, dirty repo refused) merged 5 Dec (E16); left: `bin/batch` general, R5 |
| 3b | Honest Lab (R3, R4): agents' tokens measured or `null`; manifest per run (llm-dev and project commit, card hash, resolved model, tool versions, thermal state); supervisor tokens per task (`bin/tokens`, Codex reader to validate) | after 3 |
| 4 | Lab: the 10 study cards rewritten as short cards (cause, names, tests; no code), kept in an untracked local list; the study redone on them, new configuration against production | next: the dictated set is retired (Andrew, 5 Dec; E17) |
| 5 | Weights: delete what E13/E14 make useless (candidates: Qwen3-Coder-Next 6-bit 60 GB, one of Qwen4 8-bit 72 GB / Unsloth 45 GB, gpt-oss 59 GB) | Andrew decides on the numbers |

## Open

1. After E13: run `reasoning` cards with an agent on Qwen4 Unsloth 4-bit? Agents work on splash,
   so `agent` can leave gpt-oss and `llama-server`. E14 waits for a llama.cpp upgrade.
2. Does delegating pay? One pair of the November experiment said no on cloud tokens, with a
   worker 2.5x slower than today's: measure again with short cards.
3. `card-small` is probably beaten by `card`: measure, then drop the role.
4. Claude Code through `splash claude` is one more harness to try.
5. Heat: `bin/batch` does not record the thermal state of each card yet.
6. Not now, only for a concrete need (agreed with Codex, `docs/REVIEW-DISCUSSION.md`): persistent
   request/attempt/delivery state, a supervisor through a frontier API, LM Studio.
7. E15: Qwen4 Unsloth + OpenCode is the candidate for `reasoning` (4/4 vs 2/4, 4-8x faster; two
   cards). Roles do not choose a harness yet.
