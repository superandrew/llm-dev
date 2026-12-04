# Supervisor guide

For the frontier model (Claude Code, Codex, ChatGPT) or the human who drives llm-dev.
`AGENTS.md` is for the local model that writes the code; this file is for whoever writes the
cards, launches the runs and reviews them.
Read `CONTEXT.md` first: where things stand, why the models changed, what is still open.

## Who does what

| Step | Who | Why |
|---|---|---|
| Understand the problem, design, split it into cards | supervisor | quality matters most here and it costs few tokens |
| Write the code of a card | role `card` (`bin/llm which card`), Aider | the model and its numbers are in `docs/ROUTING.md`, the only place that names it |
| One small `diff` card, speed first | Qwen3-Coder-Next on MLX 6-bit, Aider | about 2 min, but fences new files and can kill its server on a long history |
| Card that is not dictated, needs reasoning | gpt-oss-120b on `llama-server`, Aider | passed every trap card, but rewrites rather than copies |
| Open-ended card that needs test-fix loops | OpenCode on `llama-server` (gpt-oss) | slower but fixes its own failures |
| Review the diff, commit | supervisor | reading a diff is cheap |

Do not put reasoning in the local model: a dense model that thinks runs at about 14 tokens/s on
`mlx_lm.server`, so one answer takes minutes. Reason once, in the card. (On splash the same model
decodes at 40-80 tokens/s: reasoning on is an open test in `docs/ROUTING.md`.)

Write the code yourself when the card would have to dictate every line, or the logic is subtle:
the local model pays off on mechanical work (tests, CLI wiring, parsing, boilerplate).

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

- TOML front matter: `id`, `title`, `edit`, `read`, `checks`, `commit`, `edit_format`.
- `edit_format = "whole"` only for small new files. On existing files use `diff`: with `whole`
  the model rewrote `cli.py` and deleted commands.
- List under `read` every repo file the reply may mention (`models.toml`, `bin/llm`,
  `.aider.model.settings.yml`...). When a reply names a file outside the chat, Aider asks to
  add it, drops the reply's edits and the model then claims it is done: a green run with no diff.
- Cards with exact code and exact test inputs finish in about a minute and one round.
  Open-ended cards take about 10 minutes and often do not finish alone.
- When the model ignores an instruction twice, put the exact code in the card.
- Give expected test values as expressions (`65 * fit.GB`), not computed numbers.
- A `grep` check must match text the card itself dictates.
- Give the test cases with exact inputs and expected values, and say which fakes to use
  (`run=`, clock, config path). Local models write wrong tests more often than wrong code: on
  card 011 gpt-oss wrote correct code twice and failed both times on its own tests.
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
  mock to pass. Read the diff, dictate the exact call of each test, and load methods from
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
