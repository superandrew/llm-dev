# Routing: which model does which job

The one place that says who does what. Production reads the `[roles]` table of `models.toml`
(`bin/llm which ROLE`); this file says why each role points where it does, and keeps the log
of every change. Read it at the start of any session about local models.

llm-dev is both a study and an executor: new engines and models are measured apart
(`bin/llm bench`, `bin/llm eval`, `bin/study`), and what the measures confirm is promoted into
production by changing one line of `[roles]`.

## Roles today

| Role | Job | Model | Engine and weights | Evidence |
|---|---|---|---|---|
| `card` | a short card (cause, names, tests; `SUPERVISOR.md`): StudioPilot, llm-dev itself. Evidence below is on dictated cards | `qwen4-splash` | splash 1.7.6, Qwen4-35B-A3B MoE (~3B active) MLX 4-bit (32 GB) + RadixArk DFlash2 draft (0.8 GB) | study 4 Dec `runs/study-20261204-1003`: 10/10 green, 9 identical to landed, 11.1 min for 10 cards (qwen38-splash 26.6); bench: decode 211 tok/s on code, prefill 2,243 tok/s at 12k |
| `scene` | a video scene (three.js/GLSL) from a card, song-video skill | `qwen4-splash` | as `card` | inferred from `card`; Cold Peace and Chance were written by `qwen38-mlx`. Confirm on the next video batch |
| `card-small` | one small `diff` card while Andrew waits | `qwen-coder-next-mlx6` | `mlx_lm.server`, Qwen3-Coder-Next 80B MoE MLX 6-bit (60 GB) | study 12 Nov: fastest on small diffs, OOM on long histories. Probably beaten by `card` now: to measure |
| `reasoning` | a card that leaves a design choice | `qwen38-splash-think` | splash, the `card` weights with reasoning on | `cron` x3 on 3 Dec: 3/3, hidden 89/84/89 (gpt-oss 75-86), 307-339 s (gpt-oss ~85 s); promoted by Andrew trading ~4 min per card for quality |
| `agent` | OpenCode / Qwen Code with tool calls | `gpt-oss-120b-gguf-128k` | `llama-server`, gpt-oss-120b MXFP4 GGUF (63 GB) | `mlx_lm.server` cannot parse agent tool calls. Splash not tried with an agent yet |
| (none) | judging images | none | | a local model as "eye" failed (Chance, Nov) |

llm-dev is a black box for the projects that use it. They say only what kind of job they run
(`ROLE=scene bin/batch ...`; `card` is the default) and never name a model, an engine or
weights: those live only in `models.toml` and here. `MODEL=name` is for studies inside llm-dev.

## How a change gets promoted

1. Scout: a new engine, model or setting. Every Friday at 21:00 the scheduled task
   `llm-dev-scouting-settimanale` (Claude desktop app, runs while the app is open) does this and
   writes its report in `docs/scout/YYYY-MM-DD.md`. Ask Andrew before installing or downloading;
   `bin/llm fit NAME` before a download.
2. Measure apart, from a cool Mac and holding the Mac (`bin/gpu run`): `bin/llm bench`, then
   the job's own test. Register it in `docs/EXPERIMENTS.md` BEFORE the run (question,
   conditions, criterion) and give it a verdict after; a promotion cites its E-number:
   - `card`: `MODELS=NAME EVAL_MODELS="" bin/study` on the 10 cards; at least 9/10 green and
     faster than the current `card` model.
   - `reasoning`: `bin/llm eval cron --model NAME` x3, compared with the current one.
3. Promote: change the role in `models.toml`, add a line to the log below with the numbers
   before and after, update `CONTEXT.md` "State".
4. Keep the old model registered as the fallback until the new one has run real batches.

## Log

| Date | Role | From -> to | Why (measured) |
|---|---|---|---|
| 12 Nov 2026 | card | `qwen-coder-next-mlx6` -> `qwen38-mlx` | study: 10/10 against 7/10, 67 min for 10 cards (`docs/STUDY-2026-11.md`) |
| 3 Dec 2026 | card | `qwen38-mlx` -> `qwen38-splash` | same weights, new engine. bench: decode 82 against 16 tok/s on code, prefill 2x; study `runs/study-20261203-1604`: 10/10, 9 identical, median 84 s against 326 s, 26.6 against 67 min |
| 3 Dec 2026 | reasoning | `gpt-oss-120b-gguf-128k` -> `qwen38-splash-think` | `cron` x3: hidden 89/84/89 against 75-86; 320 s median against ~85 s, 20 s over the 300 s criterion; Andrew chose quality |
| 3 Dec 2026 | scene | new role -> `qwen38-splash` | split from `card` so video scenes can move on their own; same evidence as `card` |
| 4 Dec 2026 | card, scene | `qwen38-splash` -> `qwen4-splash` | new model (Qwen4-35B-A3B, out 3 Dec) on splash 1.7.6. Study: 10/10, 9 identical, 11.1 against 26.6 min. Bench: decode on code 211 against 79 tok/s, prefill at 12k 2,243 against 261 tok/s. Splash 1.7.6 measured qwen38 4-15% slower than 1.7.5 (one run each) |

## Open tests (the weekly mandate: faster tools, then bigger weights)

A faster engine is spent on quality: reasoning on, or bigger weights.

1. **Reasoning on, on splash** (no download). `qwen38-splash` with thinking on (without
   `--reasoning-effort none`) against `gpt-oss-120b-gguf-128k` for the `reasoning` role, on the
   `cron` eval x3. Criterion: 3/3 passed, median hidden tests >= 80/89, median time <= 300 s.
   If it passes, `reasoning` moves to splash and gpt-oss is only the agent.
   **Result 3 Dec** (`qwen38-splash-think`, runs `20261203-175504/180211/180952-cron`): 3/3,
   hidden 89, 84, 89 (the best ever on `cron`; gpt-oss 75-86), one round each, 307-339 s
   (median 320; gpt-oss 79-96 s). Quality criterion passed, time criterion missed by 20 s.
   Promoted by Andrew on 3 Dec despite the time.
   Next try: `--reasoning-effort low`/`medium` to cut the time.
1b. **Qwen4-35B-A3B for `reasoning`** (4 Dec, same criterion as test 1). Not promoted:
   - reasoning on, no cap: 0/3, it thought until the 64K context was full (63,598 tokens per
     request, looping on an ambiguous sentence of the spec) and never wrote code;
   - reasoning capped (`--thinking-token-budget 16384`): 2/3, hidden 0/71/63, 206-234 s;
   - reasoning off: 1/3, hidden 44/71/20, 39-96 s.
   Flaw in these runs: Aider sends `temperature=0` to every model without settings (aider
   `models.py`, `use_temperature`), so splash never applied Qwen's published sampling (temp
   1.0, top_k 20, top_p 0.95) and greedy decoding loops (one run wrote the same function 159
   times). Rerun with `use_temperature: false` (settings file through
   `AIDER_MODEL_SETTINGS_FILE`, thinking cap 16384): 3/3 green, no loops, hidden 61/64/89,
   252-504 s. Fixed the loops, still below the criterion (median 64/89). Card 025 (4 Dec) makes
   the runner do this for every splash model.
   qwen38-splash-think rerun with its own sampling: 3/3, 89/89 every time (greedy: 89/84/89),
   295, 462 and 1,591 s (the slow one thought 43k tokens).
   Speed follows how predictable the text is (splash log, tokens accepted per draft cycle):
   Qwen4 copying code 8-14 per cycle, 240-360 tok/s; reasoning greedy 3.5-5.5, 135-190 tok/s;
   reasoning sampled (temp 1.0) 2.7-4.0, 88-131 tok/s. qwen38: greedy 5.4-6.0, 59-62 tok/s;
   sampled 3.8-5.2, 29-44 tok/s. Sampling costs ~30% speed on reasoning and avoids loops.
   Next: Qwen4 8-bit (`qwen4-8bit-splash-think`), then a middle temperature
   (`--sampling-default temperature=0.6`) on both, judged on time to green.
   **Withdrawn (4 Dec):** "Qwen4 designs worse" rested on runs that were greedy, capped and
   on a uniform 4-bit quantization: see `docs/EXPERIMENTS.md` E3-E6 (invalid) and E8-E10
   (the fair tests). `reasoning` stays on `qwen38-splash-think` only until they end. Watch `card` and `scene` batches for cards that are
   less dictated; if they go red, point `scene` (or `card`) back to `qwen38-splash`.
2. **Splash with an agent.** OpenCode on `qwen38-splash`, `durations` eval x3. Criterion: 3/3 and
   median under the 109 s of OpenCode on `llama-server`. If it passes, `agent` moves too.
3. **Bigger weights on splash** (download, ask first; `bin/llm fit` first). Candidates splash
   supports: Qwen3.8-Flash-Next (`ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF:Q2_0`, already in
   `CONTEXT.md` question 5), Ornith-1.5-122B (`unsloth/Ornith-1.5-122B-GGUF:UD-Q4_K_XL`, fit to
   check against the 83 GB GPU working set). Test: the 10-card study, then the `cron` eval.
4. **`card-small`**: `qwen38-splash` is probably faster than Qwen3-Coder-Next now on small cards
   too; if a batch confirms it, remove the role.
