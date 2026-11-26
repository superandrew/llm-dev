# Delegation run 080-083: when does handing a card to the local model pay?

Prepared 2026-11-12; rules frozen the same day after the Claude-Codex exchange
(`docs/EXCHANGE.md`), before any card result. Driven by `bin/experiment`, a state machine
that can always be resumed: run it with no arguments to see where things are and what
comes next. The first run of the factory's **parallel pipeline** (the calibration that keeps
the factory aligned with new models and tools; see `docs/DESIGN.md`).

## Why

llm-dev is a software factory for Andrew's own work: a frontier model designs, local
inference does as much of the implementation as it can, Andrew approves. Time is not a
constraint. So, at equal quality, the route that uses less frontier work is better; elapsed
time and Mac time are reported, not judged.

The November study (`docs/STUDY-2026-11.md`) only compared models on cards whose code was
dictated:

- The dictated code is about the whole patch (064: 261 lines dictated, +219 landed; 068:
  71 / +63; 071: 52 / +42): the patch is written twice, in the card and by the worker.
- Every green run took 1 round. Reds took 3-4 rounds and 200-300k local tokens each.
- qwen38's time is reading the prompt (069: 46k tokens in, 0.5k out, 508 s).
- The supervisor's (cloud) tokens were never measured.

So this run compares two ways of working on comparable cards: the supervisor edits directly,
or writes a short spec and the local model writes the code.

## Arms

| arm | supervisor writes | worker |
|---|---|---|
| D, direct | the patch itself, in the repo, with the tests | none |
| S, short spec | a card with signatures, behaviour in a few bullets, the tests dictated with exact inputs and expected values, the checks; **no function bodies** (dictated lines at most ~40% of the expected patch) | `qwen38-mlx`, two runs: the first, and a replica |
| C, dictated code (the flow until now) | the card with every line | history: the 10 cards of the study |

## Cards (fixed before any result, in this order)

| card | pair | arm | task |
|---|---|---|---|
| 080 | M (medium: a module, its tool, tests) | D | `eq_cut` records the EQ Eight it adds, so that `mix_restore` takes it away |
| 081 | M | S | `mix_diff` on an automated Set: snapshots leave automated parameters out, or record the beat they were read at |
| 082 | P (small: one function, its tests) | S | `search_browser` accepts `category="max_for_live"` (the Remote Script has the root, the search refuses it as unknown), plus the tool docstring and a test |
| 083 | P | D | `get_browser_items_at_path` can start from `user_library`, `plugins` and `max_for_live`, like the search already does, with a test |

All four were checked open in the code on 12 Nov. The two small tasks were chosen by the
supervisor before any card ran (they are in the state since 15:18). D and S alternate
(D, S, S, D) so that what the supervisor learns about the code does not favour one arm.
Cards go one at a time: each starts from the commit of the one before.

## Rules

- **One fresh Claude Code session per card**, in `~/code/studiopilot`, that does only that
  card. A long session pays for rereading its own history on every message, which would
  hide the difference between the arms.
- S runs: `bin/experiment next --expect NNN:working` (once the spec exists) runs `bin/study`
  with `qwen38-mlx`, `REPEAT=2`, from the card's base commit in throwaway worktrees, into a
  folder of its own (`runs/experiment-delegation/worker/NNN-K`); results are read from that
  folder only. Timeout 2400 s, cold start, Mac on AC (not on the power strip with the night
  automation), Live closed. The first green patch is the one reviewed; if both runs are red,
  the supervisor writes the code in the same session (that cost counts).
- Every step that changes the state names the card and the step it expects
  (`--expect NNN:STEP`); otherwise it is refused and nothing changes. The dashboard does the
  same with every button.
- Andrew commits the card in `~/code/studiopilot` with `(card NNN)` in the message and names
  that commit: `bin/experiment approve NNN <sha> --expect NNN:STEP` (or the dashboard's
  "Approva il commit"). The commit must follow the card's base, be on HEAD, carry the card
  id and change code; otherwise it is refused.

## Measures, one row per card

| measure | how | role |
|---|---|---|
| approved | the commit Andrew named | gate |
| rework (S) | lines between the worker's first green patch and the approved commit, `-w`, on the card's files, `docs/` left out | gate |
| Andrew's review minutes | `bin/experiment set NNN andrew_min=N` | gate |
| cloud input-equivalent | the session whose prompt carries `[exp-delegation NNN]`, read with `bin/tokens`: input + 1.25 x cache write + 0.1 x cache read | cost |
| cloud output tokens | same session | cost, shown alongside |
| wall time to approval | card start to the approved commit's time | descriptive |
| session span | first to last message of the session | descriptive |
| first run, replica | green or red, Mac minutes, local tokens and rounds, each apart | descriptive |
| first-green-only Mac minutes | the first run alone, when green: an **estimate** (the S workflow waits for both runs) | descriptive |
| patch lines | the approved commit against its base, `-w`, on the card's files | descriptive |
| execution profile | an immutable copy taken when the worker runs: machine, macOS, model and weights identity, runtime and harness versions, prompt, thinking, context (configured, enforced or not), KV settings, max tokens, timeout, cold or warm server, other load, thermal and power; unknown fields listed | context |

## Outcome per pair (frozen 2026-11-12)

In order, `bin/experiment report` applies:

1. **Quality gate.** The S delivery is approved and came from a green worker run; rework is
   at most max(5 lines, 10% of the patch); Andrew's review of S took at most
   max(1.5 x D's, D's + 5 minutes). Review minutes not recorded: the outcome is **unknown**.
   Failing the gate: **D better**.
2. **Frontier cost.** S's cloud input-equivalent is at most 0.7 x D's, else **D better**. If
   it passes but S's cloud output is more than 1.3 x D's, the pair is **mixed**.
3. Otherwise **S worth it**.

Four cards give a signal for the next replay of the pipeline, never a default change by
themselves. Elapsed time, Mac minutes and local tokens are reported, not judged.

## After this

The pipeline continues (`docs/DESIGN.md`, section "Parallel pipeline"): task shape x
presentation, a few cards to screen a new setup, the full relevant set, then fresh work,
on the machine that will run it. Harness comparisons (Codex, OpenCode against Aider) and
faster 3B-active models belong there.

## How to drive it

    cd ~/code/llm-dev
    bin/experiment                                   # where we are, who acts, the prompt
    bin/experiment next --expect 080:todo            # start a card / run the worker / measure
    bin/experiment approve 080 <sha> --expect 080:working
    bin/experiment set 080 andrew_min=6
    bin/experiment report                            # also in runs/experiment-delegation/report.md

| step | who | what happens |
|---|---|---|
| todo | Andrew (button or `next`) | records the base commit and the start time, prints the prompt |
| working | supervisor | a fresh Claude Code session in `~/code/studiopilot` with the prompt. D: writes the patch. S: writes the short spec, then runs `next` |
| spec (S) | machine | runs the worker twice into its own folder |
| runs (S) | supervisor | the same session applies the first green patch, fixes it, shows Andrew the diff |
| working / runs -> committed | Andrew | commits with `(card NNN)`, then `approve` with that commit |
| committed -> measured | machine (`next`) | the measures above |

State in `runs/experiment-delegation/state.json` (written after every step), log in
`log.txt` next to it, worker output in `worker/`. A crash or a closed session loses
nothing: run `bin/experiment` again. Tests of the boundary cases: `tests/test_experiment.py`.
