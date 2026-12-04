# History of llm-dev, October-December 2026

Moved here on 5 Dec 2026 from `README.md` and `CONTEXT.md` when they were cut to the present.
Kept verbatim: file names and models are those of the time and may no longer exist.

## From README.md: models and measures of November


- Roles and why: `docs/ROUTING.md`, the only place that says which model does each job
  (`bin/llm which ROLE`). Do not repeat it elsewhere: it changes.
- `qwen38-mlx` (same weights on `mlx_lm.server`, thinking off with
  `--chat-template-args '{"enable_thinking":false}'`) is the fallback. On 10 real
  StudioPilot cards it was green 10/10 (gpt-oss 8/10, Qwen3-Coder-Next 7/10), 9 identical to the
  code that landed, about 5 min per card: `docs/STUDY-2026-11.md`.
- Splash backend: `model` is the id splash serves (`--model`), not a path: it answers 404 to any
  other id. A local weights folder goes in `args` after `--model-dir` (`~` expanded). The draft
  is downloaded by splash on first start into the Hugging Face cache.
- Fast fallback for one small `diff` card: `qwen-coder-next-mlx6` (Qwen3-Coder-Next 80B, MLX
  6-bit, 60 GB). Cards that need design: `gpt-oss-120b-gguf` (MXFP4 as released, 63 GB,
  `llama-server`; `-128k` for a 128k context).
- Weights kept on disk (12 Nov): only these three. The other `models.toml` entries (Qwen3-Coder-Next
  4-bit and GGUF, gpt-oss on MLX, Qwen3.6) were deleted; `bin/llm pull` brings them back.
- Model comparison, November 2026, Aider, 3 x `durations` and 3 x `cron`, each run started with
  the Mac at nominal thermal pressure:

  | Model | durations | cron |
  |---|---|---|
  | `gpt-oss-120b-gguf` | 3/3, 65-66/66 hidden, ~30 s | 3/3, 75-86/89, ~85 s, one round |
  | `qwen-coder-next-mlx6` | 3/3, 65/66, ~16 s | 1/3, 77-78/89, up to 437 s |
  | `qwen36-mlx6-nothink` (Qwen3.6 35B A3B) | 3/3, 60-64/66, ~40 s | 2/3, 69-72/89, one endless loop |
  | `qwen38-mlx` (Qwen3.8 27B dense, 12 Nov) | 3/3, 65/66, ~31-43 s | 3/3, 69-82/89, 448-687 s |
  | Nanbeige4.3 33B (dense, removed) | 0/2, 11 tokens/s | 0/3 |

  On card 011 gpt-oss wrote code that passes the real 11 tests in 2 replays of 3 (Qwen 6-bit:
  1 of 2), but every replay failed its own tests: local models write wrong tests (a real
  `models.toml` loaded, a clock not faked) more often than wrong code.
- gpt-oss-120b on `mlx_lm.server` fails: the harmony tags (`<|channel|>final<|message|>`) end up
  in the reply and Aider takes them for a file name. Qwen3.6 with thinking on returns an empty
  reply: the reasoning fills the 8192-token cap and Aider ignores the `reasoning` field.
- Engine comparison, November 2026, same Qwen3-Coder-Next, `durations` eval x5 and card 011 x2:
  MLX 6-bit passed 5/5 in 12-16 s at the first round and card 011 with 11/11 and 10/11 hidden
  tests in 6-9 min. llama.cpp `llama-server` reads prompts 50% faster and loads in 0.5 s, but
  Qwen needed 2 rounds more often, so it finished later (50-90 s); speculative decoding
  (`--spec-type ngram-mod`) and big batches (`-b 4096 -ub 2048`) gave no gain. Ollama timed out
  twice on card 011.
- Agents (`--harness opencode` or `qwen`) need `llama-server` (Ollama untested): `mlx_lm.server` fails to
  parse Qwen3-Coder tool calls. On `durations` they passed 5/5 with 64-66/66 hidden tests but took
  109 s (OpenCode) and 163 s (Qwen Code) median, against 14 s for Aider on MLX.
- `mlx_lm.server` answers with at most 512 tokens unless the model has `--max-tokens` in `args`;
  long runaway replies crash it (`metal::malloc Resource limit`), so the MLX models cap at 8192.
- `mlx_lm.server` does not enforce `ctx` and Aider does not know the window of an MLX model: a
  card whose history grows (~160k tokens) kills the 60 GB Qwen with a Metal out-of-memory. The
  server stays up answering 404 ("Empty response" in Aider) until it is restarted.


## From CONTEXT.md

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

### Measured results (November 2026, Aider)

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

### Known failure modes of the worker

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

### How to run (today)

    cd ~/code/llm-dev
    bin/batch 080 081                                  # cards from studiopilot docs/tasks/local
    bin/llm eval cron --model <name>                   # compare a model
    bin/llm fit <name>                                 # before downloading

`bin/batch` default is the role `card` (`bin/llm which card`); roles and their log are in
`docs/ROUTING.md`.

### State (2026-12-04, evening): handoff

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

### State (2026-12-04)

- **Qwen4-35B-A3B** (Qwen, open weights 3 Dec; MoE, ~3B active) on **splash 1.7.6**:
  roles `card` and `scene` since 4 Dec. Study `runs/study-20261204-1003`: 10/10 green, 9
  identical to landed, 11.1 min for the 10 cards (qwen38-splash 26.6, qwen38-mlx 67). Bench:
  decode on code 211 tok/s, prefill at 12k 2,243 tok/s. Weights `~/models/mlx/Qwen4-35B-A3B-4bit`
  (32 GB, with vision), draft RadixArk/Qwen4-35B-A3B-Dflash2 in the HF cache (splash does not
  fetch a draft for `--model-dir`: download it first). On `cron` (design, not dictation) it is weaker than
  qwen38 with reasoning (best 71/89 against 89/89; uncapped reasoning loops): role `reasoning`
  stays `qwen38-splash-think`. Details in `docs/ROUTING.md` open test 1b.

### State (2026-12-03)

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

### State (2026-11-12)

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

