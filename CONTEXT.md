# Context: local inference for StudioPilot

Read this first. It tells any LLM (Claude, Codex, a local model acting as supervisor)
where things stand, why, and what is still open. Written 2026-11-11 from the repos,
`runs/`, `studiopilot/docs/tasks/EXCHANGE.md`, `docs/STATUS.md` and past chats.
Update the "State" and "Open questions" sections when they change; keep the rest stable.

## Goal

Andrew develops StudioPilot (MCP tools + Remote Script + Max for Live meter that let an
LLM listen to and mix an Ableton Live set while the song plays). The code of each small
step is written by a LOCAL model; a frontier model supervises. Andrew wants the best
possible local setup: good code, short runs, nothing sent online for the coding work.
He prefers usable speed over a smarter model that is too slow.

## Who does what

| Role | Who | Does |
|---|---|---|
| Supervisor (S) | Claude (Claude Code / desktop chat with device access), sometimes Codex | designs, writes cards with dictated code and tests, launches `bin/batch`, reviews diffs, tries tools in Live |
| Worker (Q) | local model through Aider | writes the code of one card |
| Andrew (A) | human | listens, presses play, reviews, decides |

Rules for the worker: `AGENTS.md`. Rules for the supervisor: `SUPERVISOR.md`.
Card-writing lessons: `SUPERVISOR.md` "Writing cards" and `studiopilot/docs/tasks/EXCHANGE.md`.

## Machine

MacBook Pro 14", M3 Max, 96 GB unified memory (Mac15,10). Gets hot: under long load
thermal pressure goes to "heavy" and the GPU drops from ~1350 to 400-700 MHz, halving
decode. Compare models only from a cool start (`notifyutil -g
com.apple.system.thermalpressurelevel` = 0). Clamshell makes it worse.

## Repos

| Path | What |
|---|---|
| `~/code/llm-dev` | this toolkit: `bin/llm` (serve, bench, sweep, run, eval, fit, tui), `bin/batch`, `models.toml`, evals `durations` and `cron` with hidden tests |
| `~/code/studiopilot` | StudioPilot, `main`. Cards in `docs/tasks/`, plan in `docs/tasks/LIVE-PLAN.md`, daily state in `docs/STATUS.md`, supervisor log in `docs/tasks/EXCHANGE.md` |
| `~/code/studiopilot-local` | clone where `bin/batch` runs cards (`docs/tasks/local/`); green cards are committed here, then reach `main` |
| `~/models/mlx`, `~/models/gguf` | model weights |

## History of the model choice (why it changed)

1. **End of October**: Qwen3-Coder-Next on Ollama, Aider launched by hand, 128-262k
   context (`studiopilot/docs/tasks/README.md`). No comparison yet: it was what worked.
2. **1-4 November**: llm-dev built to measure. On the harder eval (`cron`)
   gpt-oss-120b passed 3/3, Qwen3-Coder-Next MLX 6-bit 1/3. gpt-oss-120b on
   `llama-server` became the working model (still the default of `bin/batch`).
3. **5-8 November**: StudioPilot cards 023-028 with `gpt-oss-120b-gguf-128k`: green
   cards in ~4.5 min, several reds. Cause: the Remote Script was one `__init__.py` of
   ~7000 lines; every card touching it cost ~70k prompt tokens per round (~2 min of
   prefill), so few rounds fit in 40 min (011 and 015 timed out three times).
4. **9 November**: card 031 with gpt-oss timed out after 41 min on the unsplit file.
   The supervisor split the Remote Script into area modules (`__init__.py` 332 -> 106 kB).
   From then on: **Qwen3-Coder-Next MLX 6-bit does the cards, on files under 50k tokens**
   (`LIVE-PLAN.md`). The switch is written down as a consequence of the timeout; the
   choice of Qwen over gpt-oss after the split is not argued anywhere: most likely
   speed (~15 s vs ~30 s on evals, 1-3 min vs ~4.5 min per card) on cards whose code
   is dictated.

## Measured results (November 2026, Aider)

Evals, 3 runs each, cool start:

| Model | durations | cron |
|---|---|---|
| `gpt-oss-120b-gguf` (MoE ~5B active, MXFP4, llama-server, ~37 tok/s) | 3/3, ~30 s | 3/3, ~85 s, one round |
| `qwen-coder-next-mlx6` (80B MoE, MLX 6-bit, 60 GB) | 3/3, ~16 s | 1/3, up to 437 s |
| `qwen36-mlx6-nothink` (Qwen3.6 35B A3B) | 3/3, ~40 s | 2/3, one endless loop |
| Nanbeige4.3 33B dense | 0/2, 11 tok/s | 0/3 |
| `qwen38-mlx` (Qwen3.8 27B dense, MLX 4-bit, 12 Nov) | 3/3, ~31-43 s | 3/3, 69-82/89, 448-687 s |

StudioPilot cards with Qwen3-Coder-Next MLX 6-bit, 9-11 Nov: 26 green, 13 red.
Batches: 065-070 4/6, 071-075 0/5, 076-079 4/4. Every red card was later committed by
the supervisor from the dictated text: `main` and `studiopilot-local` are equal, 507 tests OK.

Engines, same Qwen3-Coder-Next: MLX 6-bit fastest end to end (first-round passes);
llama-server reads prompts ~50% faster and loads in 0.5 s but needed more rounds;
speculative decoding (ngram) and big batches gave nothing; Ollama slowest, timed out.

## Known failure modes of the worker

- Qwen with `whole` on a NEW file: ends the file with a code fence (071). Fix: new file
  in its own card; check `! grep -q '^```' file`.
- Qwen MLX "Empty response received from LLM" = the server died of a Metal out-of-memory
  on a runaway context (061, 064); it then answers 404 to every later card until restarted.
- Copy errors on dictated code (072 lost a parenthesis).
- Local models write wrong tests more often than wrong code; fake greens seen (tests at
  module level, code that detects the mock). Always read the diff.
- Dependent cards in the same batch go red together: don't batch a card with the card it needs.
- Engine traps: gpt-oss on `mlx_lm.server` breaks (harmony tags); reasoning models on MLX
  spend the 8192-token cap thinking; `mlx_lm.server` cannot parse Qwen3-Coder tool calls,
  so agents (OpenCode, Qwen Code) need `llama-server`.

## How to run (today)

    cd ~/code/llm-dev
    bin/batch 080 081                                  # cards from studiopilot docs/tasks/local
    bin/llm eval cron --model <name>                   # compare a model
    bin/llm fit <name>                                 # before downloading

`bin/batch` default model is `qwen38-mlx` since 12 Nov (`docs/STUDY-2026-11.md`).

## State (2026-11-12)

- Cards 001-079 done and in `main`. Last batch: 076-079 green (11 Nov, 00:22).
- New live tools (place_meters, listen_ab, live_listen, mix_now, wait_pass, mix_advice,
  judge_move, diary, sidechain) partly tried in Live; see `docs/STATUS.md`.
- **Study of 11-12 Nov** (`docs/STUDY-2026-11.md`, `runs/study-latest`): 10 real cards
  (5 that went red with Qwen, 5 green) replayed with three models.
  `qwen38-mlx` 10/10 green, 9 identical to the landed code, `cron` 3/3;
  gpt-oss 8/10 (traps 5/5, controls 3/5); Qwen3-Coder-Next 7/10. Same total time per
  10 cards (55-67 min): qwen38 is slower per card but has no reds.
- **Working model is now `qwen38-mlx`**: default of `bin/batch`. Qwen3-Coder-Next MLX 6-bit
  stays for a single small `diff` card when speed matters; gpt-oss for cards that are not
  dictated. README and SUPERVISOR still name gpt-oss as working model: to update.
- Correction: the "empty file" reds of Qwen (061, 064) were a Metal out-of-memory of
  `mlx_lm.server` (Aider's history grew to ~160k tokens; nothing caps it on MLX), not a
  format trap. The fence trap with `whole` is real (071).
- Night runs: the Mac's power strip is switched off by an automation at night; unplug it from
  that strip before a long run.

## Open questions for the best setup

0. **Does delegating pay at all?** Dictated cards make the supervisor write the patch and
   the worker copy it. Experiment set up on 12 Nov, not started:
   `docs/EXPERIMENT-DELEGATION.md`, driven by `bin/experiment` (run it to see the next step).
   Its result decides whether the questions below (models, harness) matter.

1. **Cap the context on MLX.** Aider does not know the window of an `openai/<path>` model and
   `mlx_lm.server` does not enforce `ctx`: a card whose history grows kills the server
   (Qwen 064, three runs out of three). Pass `max_input_tokens` to Aider (model metadata
   file) and/or `--max-chat-history-tokens`; maybe `--kv-bits 8` on the 60 GB model. A card
   for llm-dev.
2. **Confirm qwen38 in real batches.** The study is one run per cell. Watch the next
   batches (080+) with the default and record time and reds; rerun the study x2 before
   comparing it with a new model.
3. **Card shape vs model**: still true that cheap checks matter. Fence grep for new files and
   a test-count check caught every format red and every missing or duplicated test.
4. **Heat**: long runs end at pressure 2 whatever the model (9 of 13 runs over 5 min); cool
   start before each card costs ~10% of the time. Keep cards short; record thermal state
   per run (`bin/study` does, `bin/batch` does not yet).
5. **New candidates** (not downloaded, ask first): Qwen3.8-Flash-Next 125B A6B (fits 96 GB
   only with its n-gram table on SSD or at IQ1), a 43B coding slice of it, Ripple-65B
   dense. Try them with `bin/study` on the same 10 cards.
