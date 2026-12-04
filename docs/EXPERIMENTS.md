# Experiments register

Every measure that can change a role, a setting or a belief goes here, before and after it
runs. `docs/ROUTING.md` says what production uses and cites the experiments (E-numbers) that
justify it; this file says what was measured, under which conditions, and how far to trust it.

## Rules

1. **Before the run** write: the question, the hypothesis, the conditions, the criterion.
   A criterion written after seeing the numbers is not a criterion.
2. **Conditions** are part of the result: model entry and weights (quantization), engine and
   version, harness and version, sampling as actually sent, reasoning effort and caps, context,
   thermal state at start, other heavy jobs on the Mac (`bin/gpu status`), run folders.
3. **A result is a measure, not a truth.** Write it as "n runs, under these conditions". Three
   runs of one eval are a signal: they can reject a gross claim, not settle a close one.
4. **Verdict** is one of: supports, rejects, inconclusive, invalid (a flaw in the conditions
   makes it say nothing about the question). Invalid experiments stay in the register, with the
   flaw, so nobody reuses their numbers.
5. A claim in `ROUTING.md`, `CONTEXT.md` or a chat cites its E-number. When a later experiment
   invalidates it, fix the claim there too.
6. Production changes only through an experiment with a verdict. A code change that alters
   what production sends to a model (sampling, caps, templates) is such a change.

## Known flaws to check in every experiment

- **F1, greedy decoding.** Until card 025 (4 Dec, commit 93698ed) Aider sent `temperature=0`
  to every model (aider 0.86.2, `models.py`, `use_temperature`), whatever the engine's
  defaults. Every eval before that ran greedy. Qwen warns that greedy decoding makes thinking
  models loop.
- **F2, reasoning cap.** `--thinking-token-budget 16384` on `qwen4-splash-think` (4 Dec,
  11:5x to 15:xx). Qwen documents reasoning up to 262,144 tokens.
- **F3, quantization.** `mlx-community/Qwen4-35B-A3B-4bit` is a uniform 4-bit (group 64, no
  per-layer overrides). Unsloth reports its standard `mlx_lm.convert -q` 4-bit at mean KLD
  0.3356 against 0.0432 for its dynamic 4-bit (not verified by us).
- **F4, eval is one task.** `cron` is one open-ended task with 89 hidden tests. It measures
  designing a small parser, not a codebase change.
- **F5, sampling recorded nowhere.** `meta.json` does not record engine version, model args,
  sampling or thermal state: they are reconstructed from git and logs. To fix (card 026).

## Register

| E | Date | Question | Conditions (flaws) | Result | Verdict |
|---|---|---|---|---|---|
| E1 | 3 Dec | reasoning: `qwen38-splash-think` vs gpt-oss on `cron` | splash 1.7.5, Qwen3.8-27B MLX 4-bit, thinking on, no cap; F1 | 3/3, hidden 89/84/89, 307-339 s (`runs/20261203-17*`, `-18*`) | supports, but greedy (F1): conditions differ from production after card 025 |
| E2 | 4 Dec | card: `qwen4-splash` vs `qwen38-splash` on 10 real cards | splash 1.7.6, Qwen4 MLX 4-bit uniform (F3), reasoning none, greedy (F1, harmless for dictated code?) | 10/10 green, 9 identical to landed, 11.1 min vs 26.6 (`runs/study-20261204-1003`), one run per card | supports promotion of `card`; `scene` inferred, not measured |
| E3 | 4 Dec | reasoning: Qwen4 thinking, no cap | F1, F3 | 0/3, loops until 64K context full | **invalid** (F1) |
| E4 | 4 Dec | reasoning: Qwen4 thinking, cap 16K | F1, F2, F3 | 2/3, hidden 0/71/63, 206-234 s | **invalid** (F1, F2) |
| E5 | 4 Dec | reasoning: Qwen4 reasoning off | F1 (Qwen recommends temp 0.7, presence_penalty 1.5 for non-thinking), F3 | 1/3, hidden 44/71/20 | **invalid** (F1) |
| E6 | 4 Dec | reasoning: Qwen4 thinking with model sampling | F2, F3; sampling through `AIDER_MODEL_SETTINGS_FILE`; ctx 64K | 3/3, hidden 61/64/89, 252-504 s (`runs/20261204-1356*`, `-1401*`, `-1408*`) | **invalid** for "Qwen4 reasons worse" (F2, F3); valid for "model sampling ends the loops" |
| E7 | 4 Dec | reasoning: `qwen38-splash-think` with model sampling (runner after card 025) | no cap; 8-bit download running in parallel (disk, network); thermal 0 at start | 3/3, hidden 89/89/89, 1,591 / 462 / 295 s (`runs/20261204-1421*`, `-1447*`, `-1455*`); the slow run thought 43k tokens at 29 tok/s | supports "27B reliable on `cron`"; time spread too wide for a median to mean much |
| E8 | 4 Dec | reasoning: Qwen4 4-bit thinking, model sampling, no cap, ctx 262K | F3; criterion: as E1 (3/3, median hidden >= 89/89), time compared with E7; 8-bit and Unsloth downloads running in parallel (disk, network) | 3/3, hidden 76/84/89, 1,038 / 1,017 / 566 s, 2-4 rounds, 58-110k tokens written (`runs/20261204-1526*`, `-1544*`, `-1601*`); 98-135 tok/s | rejects (median 84 < 89). Removing F1 and F2 raised it from 61/64/89 (E6) but not to the 27B; F3 still open |
| E9 | planned | as E8 with Qwen4 MLX 8-bit (`qwen4-8bit-splash-think`) | removes most of F3 | | |
| E10 | planned | as E8 with Unsloth dynamic MLX 4-bit | removes F3 at 4-bit size; download blocked by the session's permission check, waiting for Andrew; splash support unknown | | |
| E11 | planned | `card`: greedy vs Qwen's non-thinking sampling (temp 0.7, top_p 0.8, presence 1.5) on the 10-card study | production stays greedy until then (`--sampling-default temperature=0`) | | |

## Observations (descriptive, not experiments)

- Speed on splash follows how predictable the text is: tokens accepted per draft cycle in the
  splash logs (4 Dec, few requests). Qwen4: code 8-14 per cycle, 240-360 tok/s; reasoning greedy
  3.5-5.5, 135-190; reasoning sampled 2.7-4.0, 88-131. qwen38: greedy 5.4-6.0, 59-62; sampled
  3.8-5.2, 29-44. Loops are fast (7-11 per cycle): speed alone says nothing about progress.

## Corrections

- 4 Dec: card 025 made splash models use their published sampling in every run, production
  included (`card`, `scene`), without an experiment (rule 6). Restored greedy for the production
  entries `qwen4-splash` and `qwen38-splash` with `--sampling-default temperature=0` (splash
  applies it when the request sets none) until E11 decides.
- 4 Dec: the ROUTING note "Qwen4 designs worse" rested on E3-E6, all invalid for that question.
  Withdrawn; open until E8-E10.
