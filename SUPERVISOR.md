# Supervisor guide

For the frontier model (Claude Code, Codex, ChatGPT) or the human who drives llm-dev.
`AGENTS.md` is for the local model that writes the code; this file is for whoever writes the
cards, launches the runs and reviews them.
Read `CONTEXT.md` first: where things stand, why the models changed, what is still open.

## Who does what

| Step | Who | Why |
|---|---|---|
| Understand the problem, design, split it into cards | supervisor | quality matters most here and it costs few tokens |
| Write small or delicate code | supervisor | explaining it in a card costs more than writing it |
| Write the code of a short card | role `card` (`bin/llm which card`), Aider | the model and its numbers are in `docs/ROUTING.md`, the only place that names it |
| Card that leaves a design choice (algorithm, edge cases) | role `reasoning` | a model with reasoning on; see `docs/ROUTING.md` |
| Card that needs test-fix loops | role `agent` (`--harness opencode` or `qwen`) | agents run their own tests; measured in `docs/EXPERIMENTS.md` E13 |
| Review the diff, commit | supervisor | reading a diff is cheap |

Models are named only in `models.toml` `[roles]` and `docs/ROUTING.md`; this file names roles.

## The loop

1. Draft the card outside the repo (a scratch folder): a file written into the repo during a run
   shows up as a stray file.
2. Copy it to `cards/NNN-name.md`, `git add` it, start the model and run it:

        bin/llm serve card
        bin/llm run cards/NNN-name.md --model card --timeout 1800

   For an agent add `--harness opencode` (or `qwen`) with a `llama-server` model.
   For another repo pass `--repo PATH` and run from inside it; work in a clone under `~/code/`.
   For a series of cards of another repo use `bin/batch 027 028`: it starts the model if
   needed, runs each card in the clone (`REPO`, default `~/code/studiopilot-local`), commits
   the green ones there, saves the red ones in `runs/batch/` and stops the model at the end.
3. Review. Never trust `passed` alone:
   - `git status --short`: the `edit` files changed, nothing else (no stray files, nothing
     outside the repo).
   - Read the diff. Run the whole suite yourself: `python3 -m unittest discover -s tests`.
   - For a TUI, drive it in a real pseudo-terminal.
4. Fix one or two lines by hand at most (usually a wrong expected value in a test). More than
   that: rewrite the card and run it again.
5. Commit with the card's `commit` message, only when the user allows it.
6. `bin/llm stop NAME` when done: the model holds 40-60 GB of GPU memory.

## Writing cards

Cards no longer dictate code (decided with Andrew, 4 Dec 2026): a card that spells out every
line costs the supervisor about as much as writing the code. For each piece of work choose one:

- **Write it yourself** when it is a few lines, when it is delicate (processes and kill, data
  loss, concurrency, a subtle rule), or when the card would end up spelling out the lines anyway.
- **A short card** for the rest. The supervisor spends its tokens on the cause, the names and the
  tests; the local model writes the bodies.

A short card has four parts. Model: `cards/027-agent-limits.md`.

1. **Cause.** One paragraph: what is wrong or missing, why it matters, and the evidence (a run,
   an E-number, `file:line`). The model chooses better when it knows why.
2. **Do.** The behaviour in a few bullets, one per file. Name everything that other code,
   tests or checks rely on: files, functions and signatures, constants with their values, dict
   keys, CLI flags, environment variables, messages. Do not write function bodies.
3. **Tests.** Each case with its exact input and expected value, the file, the existing test to
   sit next to, and the fakes to use (`run=`, clock, config path). Describe the cases, not the test
   code. Local models write wrong tests more often than wrong code: on card 011 gpt-oss wrote
   correct code twice and failed both times on its own tests.
4. **Front matter** with the checks (below).

When a short card goes red, read why before running it again. A misunderstanding means the card
was ambiguous: fix that sentence and run once more. If it fails on the same point twice, write
that part yourself; do not turn the card into dictation.

Which role runs it: `card` when the design is settled in the card; `reasoning` when the card leaves
a choice (an algorithm, edge cases); an agent harness when the work needs running the code to get
it right. Measured so far: one short card, 027, on `card`, green first try in 27 s
(`runs/20261204-230849-027`). One card is a signal, not a measure: the 10-card study (`bin/study`)
was run on dictated cards only.

Front matter and the traps of Aider:

- TOML front matter: `id`, `title`, `edit`, `read`, `checks`, `commit`, `edit_format`.
- `edit_format = "whole"` only for small new files. On existing files use `diff`: with `whole`
  the model rewrote `cli.py` and deleted commands.
- List under `read` every repo file the reply may mention (`models.toml`, `bin/llm`,
  `.aider.model.settings.yml`...). When a reply names a file outside the chat, Aider asks to
  add it, drops the reply's edits and the model then claims it is done: a green run with no diff.
- Give expected test values as expressions (`65 * fit.GB`), not computed numbers.
- A `grep` check must match a name the card fixes (a constant, an environment variable), never
  text the model is free to word.
- A new test file needs a check that runs it (`python3 -m unittest tests.test_x -v`): an empty
  test module passes `discover`.
- With `whole`, any text line before a code fence becomes a file name.
- A file the card names as a model to copy ("like `tests/test_x.py`") goes in `read`: the
  model sees only `edit` and `read`, and otherwise guesses (pytest, wrong imports).
- A line that appears several times in a file needs an anchor (the `def` line it belongs to):
  the model edits the first matches.
- A new file in `diff` format starts empty: tell the model its SEARCH section is empty, or it
  loops on failed SEARCH blocks until the timeout.
- Green can be fake. Seen: a method indented inside the previous one (an `ast.walk` loader
  still finds it), new tests at module level that never run, and code that detects the test's
  mock to pass. Read the diff, give the exact call of each test, and load methods from
  `ClassDef.body` only.

## Models and engines

Measured in November 2026 (see the README for the numbers):

- Which model does which job is the `[roles]` table of `models.toml`; why, and the log of every
  change, is `docs/ROUTING.md`. Promote a model only through the procedure written there.
- `qwen38-mlx`: the same weights on `mlx_lm.server`, fallback (27B dense, MLX 4-bit, 15 GB,
  thinking off). Measured on 10 real cards with `bin/study`: `docs/STUDY-2026-11.md`.
- `qwen-coder-next-mlx6`: fast fallback for one small `diff` card.
- `gpt-oss-120b-gguf` / `-128k`: cards that are not dictated (MoE, about 5B active parameters,
  37 tokens/s), and the model for agents. Context 64k / 128k.
- Agents need `llama-server`: `mlx_lm.server` cannot parse Qwen3-Coder tool calls, so agents stop
  at their first step on MLX. The Qwen3-Coder-Next GGUF was deleted on 12 Nov (`bin/llm pull
  qwen-coder-next-gguf` to get it back).
- The engine matters as much as the model: models with a reply format of their own (gpt-oss
  harmony) or with reasoning go on `llama-server`; `mlx_lm.server` breaks them.
- Ollama: slowest on real cards.
- Before downloading a new model: `bin/llm fit NAME`.

## Known traps

- `mlx_lm.server` crashes on runaway replies of about 15k tokens: MLX entries cap at 8192.
- `mlx_lm.server` does not enforce `ctx` and Aider does not know an MLX model's window: on a
  card whose history grows, Qwen3-Coder-Next 6-bit dies of a Metal out-of-memory and answers 404
  to every later card ("Empty response" in Aider). Restart the server before the next card.
- A reasoning model on MLX can spend the whole cap thinking and return an empty reply: turn
  thinking off (`--chat-template-args '{"enable_thinking":false}'`).
- Heat: under load the Mac reaches thermal pressure "heavy" and the GPU drops from about 1350 to
  400-700 MHz, halving decode speed. Compare models only from a cool start
  (`notifyutil -g com.apple.system.thermalpressurelevel` is 0) and watch `macmon`.
- OpenCode uses `$PWD` as its working folder; the runner sets it to the run's repo.
- Qwen Code needs `node` on `PATH` (installed with `fnm`).
- Agents run shell commands without asking and without a sandbox: run them only on throwaway
  repos (evals, clones) or on a clean tree you can reset.
- Slow downloads from Hugging Face (4 Dec): a new model is served from the US CDN with a cache
  miss, 0.4 MB/s per connection; `hf download` reached 5 MB/s. With
  `HF_XET_HIGH_PERFORMANCE=1 hf download ...` (many parallel connections) 94 MB/s. Log in once
  with `hf auth login` (Andrew's token, read only). `bin/llm pull` does not set it yet.
- `llm_errors` in `meta.json` lists model or server errors: a run with errors is a broken
  server, not a weak model.

## Codex

Codex reads `AGENTS.md` too: as supervisor it follows this file, not the rules in `AGENTS.md`.
`bin/llm run` talks to the model server on `127.0.0.1`, so Codex's sandbox must allow local
network access.
