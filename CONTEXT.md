# Context: llm-dev, the local-model engine for StudioPilot and the other projects

Read this first. It tells any LLM (Claude, Codex, a local model acting as supervisor)
where things stand, why, and what is still open. Written 2026-11-11 from the repos,
`runs/`, `studiopilot/docs/tasks/EXCHANGE.md`, `docs/STATUS.md` and past chats.
Update the "State" and "Open questions" sections when they change; keep the rest stable.
Measures and how far to trust them: `docs/EXPERIMENTS.md` (a claim without an E-number is a
hypothesis).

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
One model at a time (Andrew, 4 Dec): coding jobs run with nobody using the Mac, so a model may
take all the memory the GPU can use (~83 GB working set). Never pick weights to leave room for a
second model.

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

`bin/batch` default is the role `card` (`bin/llm which card`); roles and their log are in
`docs/ROUTING.md`.

## State (2026-12-04, 23:20): handoff, read first

- **Why Qwen4 looked worse than Qwen3.8 on design:** our setup, not the model. Aider (no tool use, drops reasoning
  between rounds, F6), uniform 4-bit weights (F3), int8 KV/states, agents' 32K output cap (F7). Register: `docs/EXPERIMENTS.md` E8-E14.
- **Agents fixed** (commit a5c09a3, written by qwen4-splash from a short card): output cap 131072, request timeout 1 h, in meta.json.
  First valid agent runs on Qwen4 8-bit: OpenCode 89/89 (twice), Qwen Code 87/89. With Aider: median 64-84.
- **Running at handoff:** a smoke test, one `cron` run per agent on `qwen4-8bit-fidelity-think` (started from the session, may die
  with it: check `bin/gpu status`, `ls -t runs | head`). Then relaunch the night: `nohup bin/gpu run night -- zsh
  state/night-20261204.sh > state/night-20261204.log 2>&1 &` (E13 agents x 3 models, then E14 llama.cpp + MTP; GGUF is downloaded).
- **Decided with Andrew:** no more dictated code. Either Claude writes small/delicate code itself, or the local model gets a short card
  (goal, cause, names, acceptance tests). `SUPERVISOR.md` 'Writing cards' rewritten on 4 Dec; `AGENTS.md` rule 1 says it too.
  Not yet: the 10-card study measures dictated cards only, and the song-video skill and StudioPilot `EXCHANGE.md` still dictate.
- **Next, Andrew's redesign:** llm-dev becomes a general tool to build any software, with no StudioPilot or video content inside:
  Workshop (runs cards), Lab (tries model x engine x harness x settings), Rules (cards, measuring, promotion). Claude Code via
  `splash claude` is one more harness to try. New rule: a result that contradicts public benchmarks means 'suspect setup', check
  sampling, template/reasoning, quantization, output limits/timeouts, harness before any verdict.
- **Talking to Andrew:** result in one line, then a small table. No walls of text, no card numbers without saying what they do.

## State (2026-12-04, evening): handoff

Read `docs/EXPERIMENTS.md` first: every measure of 3-4 Dec is there with its conditions and verdict.
- **Question open:** does Qwen4-35B-A3B reason (role `reasoning`, `cron` eval) as well as
  `qwen38-splash-think`? Andrew expects yes (official coding benchmarks favour Qwen4). The early
  "no" was invalid: Aider forced temperature 0 (fixed, card 025) and a 16K reasoning cap (removed).
  E8 (fair sampling, no cap, uniform 4-bit): 76/84/89 against the 27B's 89/89/89 (E7). Last known
  flaw: the uniform mlx-community 4-bit quantization (F3).
- **Next:** E9 Qwen4 MLX 8-bit (`qwen4-8bit-splash-think`) and E10 Unsloth dynamic 4-bit
  (`qwen4-ud4-splash-think`, splash support not checked), same criterion as E8, each under
  `bin/gpu run`. Then E11 (`card` sampling) and card 026 (runner records conditions in meta.json).
- **Downloads** (were running at handoff, may have stopped with the session): 8-bit into
  `~/models/mlx/Qwen4-35B-A3B-8bit` (8 of 12 shards), Unsloth into
  `~/models/mlx/Qwen4-35B-A3B-UD-MLX-4bit` (3 of 7). Check `pgrep -fl "hf download"`; resume with
  `HF_XET_HIGH_PERFORMANCE=1 hf download REPO --local-dir DIR` (hf: `~/.local/bin/hf`, a symlink to mlx-lm's `/opt/homebrew/opt/mlx-lm/libexec/bin/hf`; Andrew
  is logged in). Verify every shard of `model.safetensors.index.json` exists before a run.
- **Production:** `card`/`scene` = `qwen4-splash`, greedy pinned with `--sampling-default
  temperature=0` until E11; `reasoning` = `qwen38-splash-think` until E9/E10.
- **New today:** `bin/gpu` semaphore (one heavy job at a time; batch, study and video renders
  take it); the chance-visual session was told. Andrew: one model at a time, it may use all memory.

## State (2026-12-04)

- **Qwen4-35B-A3B** (Qwen, open weights 3 Dec; MoE, ~3B active) on **splash 1.7.6**:
  roles `card` and `scene` since 4 Dec. Study `runs/study-20261204-1003`: 10/10 green, 9
  identical to landed, 11.1 min for the 10 cards (qwen38-splash 26.6, qwen38-mlx 67). Bench:
  decode on code 211 tok/s, prefill at 12k 2,243 tok/s. Weights `~/models/mlx/Qwen4-35B-A3B-4bit`
  (32 GB, with vision), draft RadixArk/Qwen4-35B-A3B-Dflash2 in the HF cache (splash does not
  fetch a draft for `--model-dir`: download it first). On `cron` (design, not dictation) it is weaker than
  qwen38 with reasoning (best 71/89 against 89/89; uncapped reasoning loops): role `reasoning`
  stays `qwen38-splash-think`. Details in `docs/ROUTING.md` open test 1b.

## State (2026-12-03)

- llm-dev is Andrew's main project: the engine with which local models build StudioPilot and
  the song videos (Cold Peace 27-28 Nov, Chance 29-30 Nov, both with `qwen38-mlx`). It is a
  study and an executor: what the study confirms is promoted to production through
  `docs/ROUTING.md`.
- **Splash** (incoai, 1.7.5, `brew install incoai/tap/splash`) is a fourth backend (card 023).
  On the same Qwen3.8 27B MLX 4-bit weights: decode 82 against 16 tokens/s on code, prefill
  ~2x. Study `runs/study-20261203-1604`: 10/10 green, 9 identical to landed, median 84 s per
  card against 326 s, 26.6 min for the 10 cards against 67. **Role `card` is `qwen38-splash`
  since 3 Dec.** `qwen38-mlx` stays as fallback.
- **Roles** (card 024): `[roles]` in `models.toml`, every command takes a role
  (`bin/llm serve card`), `bin/batch` defaults to `card`. Card 024 was written by
  `qwen38-splash` in 2 min.
- **Delegation experiment** (080-083, `bin/experiment report`): all measured. Pair M: writing
  directly (D) cost less cloud input than spec + worker (S/D = 1.36); pair P unknown (review
  minutes not recorded). The worker then was `qwen38-mlx` (11-28 min per card). A signal, not
  a change of default.
- Video projects still name `MODEL=qwen38-mlx` (song-video skill `references/cards.md`,
  `cold-peace-visual/run-notte.sh`): to switch to `MODEL=card`.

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

## Open questions for the best setup

The weekly mandate: find faster tools, then spend the speed on quality (reasoning on, bigger
weights). The concrete next tests, with their criteria, are under "Open tests" in
`docs/ROUTING.md`.

0. **Does delegating pay at all?** Measured (see State, 3 Dec): one pair says no on cloud
   tokens, one is unknown. With splash the worker is 2.5x faster, so the S workflow (spec +
   worker) should be measured again before deciding.

1. **Cap the context on MLX.** Aider does not know the window of an `openai/<path>` model and
   `mlx_lm.server` does not enforce `ctx`: a card whose history grows kills the server
   (Qwen 064, three runs out of three). Pass `max_input_tokens` to Aider (model metadata
   file) and/or `--max-chat-history-tokens`; maybe `--kv-bits 8` on the 60 GB model. A card
   for llm-dev.
2. **Confirm qwen38-splash in real batches.** The study is one run per cell. Watch the next
   batches with the role `card` and record time and reds.
3. **Card shape vs model**: still true that cheap checks matter. Fence grep for new files and
   a test-count check caught every format red and every missing or duplicated test.
4. **Heat**: long runs end at pressure 2 whatever the model (9 of 13 runs over 5 min); cool
   start before each card costs ~10% of the time. Keep cards short; record thermal state
   per run (`bin/study` does, `bin/batch` does not yet).
5. **New candidates** (not downloaded, ask first): Qwen3.8-Flash-Next 125B A6B (fits 96 GB
   only with its n-gram table on SSD or at IQ1; splash serves a Q2_0 of it), a 43B coding
   slice of it, Ripple-65B dense, Ornith-1.5-122B (splash). Try them with `bin/study` on the
   same 10 cards.
