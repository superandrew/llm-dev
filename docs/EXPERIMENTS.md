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
- **F6, reasoning dropped between rounds.** Qwen4 runs with `preserve_thinking` on by default (model
  card); Aider sends back only the answer: E8 run `152655` received 62k tokens in round 1 and sent
  ~11k in round 2. Affects every model that needs more than one round.
- **F7, agent output cap and timeout.** Qwen Code caps output at 32K by default (`DEFAULT_OUTPUT_TOKEN_LIMIT=32e3`), treats `finish_reason=length` as a failure and resends the whole request; in run `222638` the same 18,060-token request went out 9 times, the first cut at 16,000 output tokens. OpenCode left run `221944` after one 29,455-token answer without writing the file. `agent_command` set neither limit nor timeout. Fixed by card 027.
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
| E12 | 4 Dec | reasoning at reference fidelity: Qwen4 MLX 8-bit (`qwen4-8bit-fidelity-think`), `--kv-format bf16`, `--cached-states exact`, effort absent (template default `high`) | removes F3 mostly and splash's int8 KV and int8 restored DeltaNet states (splash help: "a restored state can differ at near ties"; Aider rounds restore them). Still: Aider strips reasoning between rounds while Qwen4 defaults to `preserve_thinking` (F6). Model sampling, no cap, ctx 262K, splash 1.7.6. Criterion (set before): 3/3, median hidden >= 89/89. If it passes, remove one factor at a time | 3/3 green, hidden 88/64/63, 155/267/261 s, one round each, 12-20k tokens written (E8: 58-110k, 2-4 rounds) (`runs/20261204-212321*`, `-212557*`, `-213025*`). Day rule with `*/2` right in run 1 (only miss: `13 * fri` gave the 13th, not Friday 2nd). Runs 2-3: plain bugs in `next_run` (off-by-one minutes, no 8-year limit) that the 3 visible tests do not catch; the model cannot run its own code under Aider | rejects (median 64 < 89). Fidelity settings did not close the gap; faster and shorter reasoning than E8. Next: E13, same server with an agent harness (Qwen Code) |
| E13 | 4-5 Dec night | harness: do agents (Qwen Code, OpenCode) beat Aider on `cron`? Models: `qwen4-8bit-fidelity-think`, `qwen4-ud4-fidelity-think` (Unsloth, replaces E10), `qwen38-splash-think` | `bin/llm eval cron --harness qwen|opencode` x3 each (8-bit: the 2 smoke runs of the evening count), timeout 2400 s, model sampling (splash defaults; agents may send their own: to check in the logs), GGUF download in parallel; script `state/night-20261204.sh`, log `state/night-20261204.log`. Smoke: 8-bit + Qwen Code 87/89 in 837 s (2 provider retries ~10 min). Criterion (set before): per model and harness, median hidden and time vs its Aider runs (E7, E8, E12); a harness wins if its median is higher on 2 of 3 models | valid runs, all `cron` 3/3 green per cell. Qwen4 8-bit: OpenCode 89 x4 (smoke 455; night 253 first try, 496, 569; median ~476 s), Qwen Code 89 x3 (747, 705, 979; median 747 s). Qwen4 Unsloth 4-bit: Qwen Code 89 x3 (554, 371, 686; median 554 s), OpenCode 89/88/89 (422, 293, 399; median 399 s). qwen38-splash-think: OpenCode 89 x3 (3068, 3058, 3026 s), Qwen Code 89 x3 (1474, 3007, 1312; median 1474 s). Aider references: Qwen4 8-bit 88/64/63 (E12), qwen38 89 x3 median 462 s (E7). Invalid: `221944`, `222638` (F7). Log `state/night-20261204.log` | criterion formally not met: agents beat Aider clearly on 1 model (Qwen4 8-bit, 89 vs median 64), tie on qwen38 (89 = 89, agents 3-6x slower), Unsloth has no Aider runs. Finding: with an agent, Qwen4 reaches qwen38's quality (89/89) and Unsloth 4-bit + OpenCode is the fastest 89 measured on design (median 399 s vs 462). Candidate for `reasoning`; Andrew decides |
| E14 | 5 Dec night | engines with drafts: Qwen4 GGUF Q4_K_M on llama.cpp, without and with its built-in MTP, against splash + DFlash2 | `state/night-20261204.sh`, GGUF downloaded (`~/models/gguf/Qwen4-35B-A3B`, 33 GB, download exit 0) | not run: llama.cpp 0.8.0 (Homebrew) stops at load, `unknown pre-tokenizer type: 'qwen4'`; 1.1.0 is available | no verdict; needs `brew upgrade llama.cpp` (ask Andrew), then rerun |
| E11 | planned | `card`: greedy vs Qwen's non-thinking sampling (temp 0.7, top_p 0.8, presence 1.5) on the 10-card study | production stays greedy until then (`--sampling-default temperature=0`) | | |
| E15 | 5 Dec | `reasoning` on real cards: Qwen4 Unsloth 4-bit + OpenCode (A) against today's `reasoning`, `qwen38-splash-think` + Aider (B) | StudioPilot short-spec cards 081 (mix_diff leaves out automated values, 3 functions + tool + 3 tests) and 082 (search_browser accepts max_for_live), landed in main; `bin/study` from the commit before landing, REPEAT=2, timeout 2400 s, model sampling, cool start; `state/e15.sh`. Criterion (set before): green = checks + whole suite OK + diff read with no fake green; A becomes the candidate for `reasoning` if it is green on at least as many runs as B and its median time is at most 1.25x B's | A green 4/4: 081 107 s, 101 s; 082 62 s, 50 s (`runs/study-e15-A`). B green 2/4: 081 red twice (451, 415 s; Aider hit the 64K context of `qwen38-splash-think`, 60,243 input tokens), 082 green 503, 572 s (`runs/study-e15-B`). 081 patch of A read: the spec's three functions, the `diff` filter, the `restore_ops` skips, the tool; only noise is the runner's trailing-space strip in `server.py` | criterion met: A is the candidate for `reasoning`, 4-8x faster. Flaw: B ran with 64K context against A's 262K, so B's 081 reds are partly setup; speed and 082 are not. Two cards, one project: a signal |
| E16 | 5 Dec | does delegating with a short card cost fewer frontier tokens than writing directly? First pair, restructuring step 3 | Two comparable runner changes, specs in `work/llm-dev/e16/` (untracked): A, outcomes of a run (R1, R4) -> S, the supervisor writes a short card and the local model codes it (`qwen4-ud4-fidelity-think` + OpenCode, E15 candidate; budget 2 local runs, then the supervisor finishes and those runs still count); B, stray files after the checks (R2) -> D, the supervisor writes the code. One fresh Claude Code session per arm (same model), each in its own worktree, run in parallel; tokens with `bin/tokens cloud` on each whole transcript; final review in the main session, same for both and not counted. Criterion (set before): delegation pays on this pair if S's input-equivalent and output tokens are both at least 20% below D's and both patches are accepted (suite green, spec acceptance covered, diff read). Otherwise 'not shown'. One pair is a signal, not a rule | S (spec A delegated): 14 messages, input-equivalent 211,739, output 5,925; one local run, green in 98 s, no hand fix; card has no code lines (names, outcomes, test cases), the worker chose the folder loop and wrote +299 test lines; branch `claude/e16-s-outcomes-b00cbf` `8cead28`, suite 261 OK. D (spec B direct): 16 messages, input-equivalent 210,940, output 9,582; branch `claude/e16-d-stray-e01ab8` `302786e`, suite 258 OK. Both diffs read and accepted. Specs written in the main session, not counted, same for both | not shown: input-equivalent equal (S +0.4%), output S -38%; the 20% bar is missed on input. Reading the code to write a good card costs about what writing it costs; the saving is in output and in the Claude time the local model spends. One pair |
| E17 | 5 Dec | the 10-card study with the new configuration: does Qwen4 Unsloth + OpenCode (E15 candidate) hold on the 10 real StudioPilot cards, and do `bin/study` and the merged runner (outcomes, stray files after checks, dirty repo refused) work end to end? | `bin/study` default 10 cards (5 traps, 5 controls; dictated cards), REPEAT=1, timeout 2400 s; arm N = `qwen4-ud4-fidelity-think` + OpenCode; arm P = role `card` (`qwen4-splash` + Aider) as reference with the new runner (E2: 10/10, 11.1 min); `state/e17.sh`. Criterion (set before): N at least 9/10 green after reading the diffs; no run lost to a runner error | N: 10/10 green, 9 identical to landed, 31-92 s per card, 663 s for the 10 (E2 `card`: 11.1 min) (`runs/study-e17-N`). The merged runner and `bin/study` ran end to end with no runner error. Arm P stopped by Andrew's decision at its first card | runner part passed. Quality part void: on dictated cards the task is copying, so 10/10 says nothing about design. Andrew, 5 Dec: dictated cards serve no purpose any more; the dictated set is retired from `bin/study` and the study moves to short cards (restructuring step 4) |

## Observations (descriptive, not experiments)

- E8 failures, read on 4 Dec evening (hidden tests rerun on each run's diff): both runs under
  89 fail `matches_8`, `next_17`, `next_18`, the day rule with `*/2`. The card says a field that
  starts with `*` does not count; Qwen4 reasoned for tens of thousands of tokens (62k in round 1
  of `152655`) and chose "restricted = set is not the full range" against the text. The 27B (E7)
  read it literally in a few lines. Other misses are plain bugs (day 0 in date arithmetic,
  10 tests in `152655`; `5/20` and `@hourly` in `154414`). Qwen4 needs 2-4 Aider rounds, the 27B
  one. Hypothesis: the gap is spec-following on an odd sentence, not ability to design.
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
