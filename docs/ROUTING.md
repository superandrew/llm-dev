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
| `card` | a card with dictated code: StudioPilot, video scenes, llm-dev itself | `qwen38-splash` | splash 1.7.5, Qwen3.8 27B dense MLX 4-bit (15 GB) + DFlash2 draft (3.9 GB) | study 3 Dec: 10/10 green, 9 identical to landed, 26.6 min for 10 cards |
| `scene` | a video scene (three.js/GLSL) from a dictated card, song-video skill | `qwen38-splash` | as `card` | inferred from `card` (same kind of dictated card); Cold Peace and Chance were written by `qwen38-mlx`, 46 commits. Confirm on the next video batch |
| `card-small` | one small `diff` card while Andrew waits | `qwen-coder-next-mlx6` | `mlx_lm.server`, Qwen3-Coder-Next 80B MoE MLX 6-bit (60 GB) | study 12 Nov: fastest on small diffs, OOM on long histories. Probably beaten by `card` now: to measure |
| `reasoning` | a card that is not dictated, needs design | `qwen38-splash-think` | splash, the `card` weights with reasoning on | `cron` x3 on 3 Dec: 3/3, hidden 89/84/89 (gpt-oss 75-86), 307-339 s (gpt-oss ~85 s); promoted by Andrew trading ~4 min per card for quality |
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
2. Measure apart, from a cool Mac: `bin/llm bench`, then the job's own test, with a criterion
   written here BEFORE the run:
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
2. **Splash with an agent.** OpenCode on `qwen38-splash`, `durations` eval x3. Criterion: 3/3 and
   median under the 109 s of OpenCode on `llama-server`. If it passes, `agent` moves too.
3. **Bigger weights on splash** (download, ask first; `bin/llm fit` first). Candidates splash
   supports: Qwen3.8-Flash-Next (`ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF:Q2_0`, already in
   `CONTEXT.md` question 5), Ornith-1.5-122B (`unsloth/Ornith-1.5-122B-GGUF:UD-Q4_K_XL`, fit to
   check against the 83 GB GPU working set). Test: the 10-card study, then the `cron` eval.
4. **`card-small`**: `qwen38-splash` is probably faster than Qwen3-Coder-Next now on small cards
   too; if a batch confirms it, remove the role.
