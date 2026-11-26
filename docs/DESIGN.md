# Local LLM Dev: design

Revised 2026-11-12 after the Claude-Codex exchange (`docs/EXCHANGE.md`) and Andrew's
clarifications. Replaces the first dashboard design (`docs/DASHBOARD.md`, removed).
Repository name `llm-dev`; visible name *Local LLM Dev*.

## 1. What it is

A **software factory for Andrew's own work**, on the Mac at hand. A request ("build this
change", in any of his repositories and kinds of software) goes to a supervisor (Claude
Code, Codex, or a local supervisor). A frontier model does the solid design; local inference
does as much of the implementation as it can; Andrew answers questions and approves a patch
whose checks ran on exactly that revision. Closing the chat loses nothing: another session
resumes from the stored state.

- **macOS only.** No Windows or Linux work.
- **Time is not a constraint.** No deadlines; this is Andrew's personal work. Three days or a
  week for a feature makes little difference.
- **What to optimise**: the most useful development work out of the Mac. At equal quality,
  the route that uses less frontier work is better. Cloud and local tokens, elapsed time,
  Mac time, review effort and rework are all recorded; quality gates, frontier usage decides,
  the rest is descriptive.
- **Reusable, not a product.** Project settings and model/tool integrations are kept
  reusable so the factory can serve other repositories and machines; it may go on GitHub one
  day, but replicability for others is not a goal.

What it promises, in one line: *delegate coding work to local models from the supervisor you
already use, and get a Git revision with its checks, run history and cost.*

## 2. Three parts, one direction of dependency

| part | what it owns | depends on |
|---|---|---|
| **`llm-dev`, the factory** | projects, requests, attempts, deliveries; the worker runner (Aider/OpenCode with a local model, in a throwaway worktree); model serving and machine profiles; checks; costs; the CLI; the dashboard | nothing project specific |
| **the parallel pipeline** (`llm-dev-lab` later) | calibration: replays representative work on new models, runtimes, coding tools and machines, and says which profile wins for which kind of work; the delegation run 080-083 is its first run | the factory's CLI only |
| **a client project** (StudioPilot is the first) | its repository, its `.llm-dev.toml` (checks, kinds of work, defaults, optional goals), its cards and plan | the factory, through the CLI and the config file |

Rules:

- The factory never names a person, a client project or a path of one machine. Defaults come
  from the project's `.llm-dev.toml` and the machine's files under `~/.llm-dev/`.
- The pipeline never reads the factory's files directly: it calls the CLI and reads its JSON.
  When it needs more, the CLI grows.
- A pipeline result changes a factory default (for a kind of work, on a machine) only through
  a normal change, with the pipeline report linked.
- Pipeline and factory stay in one repository until the CLI has carried one real pipeline
  run; then the pipeline moves to its own repository.

## 3. The work model

### Records (step 1)

Three records, one authoritative file per request, English identifiers for states.

**Request**: `id` (`r-20261112-001`), `project`, `title`, `text`, `base` (Git commit, fixed at
creation), `state`, `version` (grows with every change), `supervisor` (`claude-code`, `codex`,
`local`, `human`), `kind` (the kind of work, from the project config), `tags`,
`waiting_for` (optional text: why the request is paused, set by the supervisor, cleared when
the answer is written into the request), times.
States: `open` -> `working` -> (`waiting` <-> `working`) -> `review` -> `approved` |
`rejected` | `abandoned`. `waiting` and `waiting_for` change together, atomically.

**Attempt**: one run of the worker, or one piece of work by the supervisor. `id`, `kind`
(`worker` | `supervisor`), `key` (idempotency key of its start), `spec` (path and hash of the
card or brief), `base`, `status` (`reserved` | `running` | `green` | `red` | `error` |
`timeout` | `interrupted`), `profile` (an immutable copy of the effective execution profile,
section 6), `patch` (file and hash), `checks` (command, exit code, output file, check config
hash), `local_tokens` (sent, received, rounds), `errors`, times, `run_dir`. The attempt owns
its folder: the runner is told where to write; nothing is found later by "the latest folder".

**Delivery**: the patch proposed for review. `id`, `from_attempts`, `revision` (a commit
created by llm-dev whose parent is `base`, kept under `refs/llm-dev/<request>/<delivery>`),
`patch_hash`, `checks` (run in a clean worktree at that revision, with the check config hash),
`state` (`proposed` | `approved` | `rejected` | `superseded`), and the approval fields:
`approved_revision`, `approved_by`, `approved_at`, `review_minutes`.

Deferred until needed: a structured Question record (`waiting_for` covers the pause), a
public event stream, landing.

### Storage and concurrency

- `~/.llm-dev/projects/<project>/requests/<id>/request.json` is the **one authoritative
  file** of a request: the request, the index of its attempts, its deliveries with their
  approval. Written atomically (temp file + rename) under the request lock (`fcntl`).
- `attempts/<id>/` holds artifacts only (run folder, patch, check outputs), immutable once
  the attempt is complete. `activity.jsonl` next to it is a derived history for people and
  for resuming; it never decides anything.
- **Conditional mutations.** Every command that changes a request takes
  `--expect-version N`; under the lock, a different version fails with `stale` and changes
  nothing. Approve and reject also name the delivery and its revision, and are refused unless
  that delivery is the current one and its checks passed on that revision with the recorded
  check config; the checks' record is re-read under the lock.
- **Long runs.** `attempt start` reserves the attempt id and folder under the lock (repeating
  the same `--key` returns the same attempt). Inference runs without the request lock.
  `attempt finish` records the result. A late result stays inspectable but cannot advance a
  superseded delivery. Completion never promotes to a delivery by itself. On restart, an
  attempt left `running` with no live process becomes `interrupted`; nothing is rerun by
  itself.
- **One worker lock per model server**, separate from request locks: two requests that want
  the same server queue.
- **Git ref before record.** The delivery commit and its ref are created first, then the
  record. On start, the tool reconciles: a ref without a record is an orphan, reported and
  never approved; a record without its ref is marked broken.

### Costs

| measure | source | when missing |
|---|---|---|
| quality: approved, rework, rejected deliveries | records | - |
| review minutes | asked at approval, else "not recorded" | gate unknown |
| frontier usage | cloud tokens: Claude Code transcripts (`bin/tokens`), Codex session logs (importer to write), or `cost add` by the supervisor | "unknown", never 0 |
| local tokens, Mac minutes, elapsed time | attempts, records | descriptive |

## 4. The CLI

`llm-dev`, JSON on stdout (`--human` for tables), exit 0 ok, 2 bad input, 3 `stale` or
refused, 4 not found; errors as JSON: `{"ok": false, "error": {"code": "stale", ...}}`.
Commands marked (v) change state and require `--expect-version`.

| command | does |
|---|---|
| `project init [--root DIR]` | registers the repository, writes a `.llm-dev.toml` to fill in |
| `request create --title T [--text-file F] [--base REV] [--kind K] [--tag X]` | new request at `base` (default `HEAD`) |
| `request show ID` / `request list [--state S] [--tag X]` | the request with attempts, deliveries, costs, and `next`: who acts and how |
| `request brief ID` | a prompt for a new supervisor session to resume it |
| `request pause ID --waiting-for TEXT` (v) / `request resume ID --answer TEXT` (v) | `waiting` with its reason; the answer is written into the request |
| `attempt start ID --spec FILE [--profile P] [--key K]` (v) | reserves an attempt; `attempt run` = start + run the worker + finish |
| `attempt finish AID` / `attempt show AID` | records or shows one attempt |
| `deliver ID (--attempt AID \| --worktree DIR)` (v) | delivery commit and ref, checks at it, state `review` |
| `approve DID --revision SHA [--review-min N]` (v) / `reject DID --reason T` (v) | bound to the current delivery and its checked revision |
| `review DID` | prints `git show <sha>`, or `--worktree` makes a detached worktree at the SHA |
| `publish DID --forge` | later: a branch and a pull request, link kept on the delivery; a remote is not a permission to push |
| `cost add ID ...` / `cost import ID --claude-session S` | frontier usage |
| `status` | everything that waits for Andrew, across projects |
| `models ...` | today's `bin/llm` (serve, stop, status, bench, fit, pull) |
| `agent-guide` | the text for the client repo's `AGENTS.md` / `CLAUDE.md` |

The pipeline needs only: `request create --tag --kind`, `attempt run` (with `--profile`,
`--repeat`, `--base`), `request show` / `attempt show`, and `deliver` / `approve` for the
routes where a supervisor works. Everything it compares it computes from that JSON.

## 5. The application

Same server as today (standard library, localhost, token, closed list of actions), reading
the store through the CLI's functions. English by default, Italian from a small catalog;
stored values never translated.

### First launch and project creation

The first screen asks **What do you want to build?**. The user can describe an idea,
mention an existing local folder, or paste a Git repository URL in the same field.
An empty project list still offers **New project**. Returning users can also open
their projects and review ongoing work.

1. **Describe the project.** Save the conversation as a draft before any repository
   exists. Send the brief to the supervisor selected in Preferences. Ask it to clarify
   what the first usable version should do and whether to create, open or clone a repo.
2. **Review the proposed setup.** Show the name, local destination, optional source URL
   and agreed requirements. On confirmation, initialize a Git repository, register the
   existing one, or clone it into the chosen location. Report setup errors on the draft
   so it can be corrected and retried. Preserve existing files when opening a project.
3. **Start development.** Save the agreed brief in the repository and register it in the
   Factory. The supervisor plans the first version, creates work requests and delegates
   implementation to the configured local worker. The user follows progress and reviews
   the first checked delivery in the app. Later changes use the same review flow.

### Supervisor and preferences

The product target is a conversation in the app. Start with one working supervisor
integration on the Mac, then add another through the same interface for sending a
message, receiving a reply and resuming a conversation. The app retains the draft,
requirements and link to the supervisor session across reloads. The existing copy
instructions action can serve as a fallback while native conversation is implemented.

Preferences select the supervisor tool and model, the local worker harness and execution
profile, and a default parent folder for new projects. A project can override these
defaults. Resolve the effective worker profile against the Mac running the job and record
it with the attempt. Show available choices and setup errors in Preferences.

Start with a local web app. Keep project setup, supervisor sessions and execution in
the local backend so a future macOS wrapper can reuse the web UI and API.

### Work and review

Once projects exist, show requests that need a reply or review, followed by active work
and recent deliveries. Show who acts next. Machine telemetry has its own page.

**Request page**: text and base; activity; attempts (profile, status, rounds, tokens,
errors, retries, links to log, spec and patch); the delivery with its diff and the checks at
its revision; Approve / Reject bound to delivery, revision and version; costs with unknowns
marked. The pipeline gets its own page (runs, profiles compared per kind of work and machine).

## 6. Machines and execution profiles

- `~/.llm-dev/machines/<host>.toml`: what this Mac can run (models, quantisations, runtimes,
  context limits, scheduling). Today an M3 Max 96 GB; an M2 Ultra 192 GB may coexist, with its
  own file and its own pipeline runs.
- A project asks for a **kind of work** (`dictated-diff`, `short-spec`, `new-module`,
  `open-task`), never for a model. The machine file maps each kind to the profile that won it
  on this machine.
- Each attempt keeps an immutable copy of the **effective** profile: machine model, memory,
  macOS; model name, weights identity (file names, sizes and config hash), runtime and
  harness versions, prompt or template, thinking mode, context configured and whether it is
  enforced, KV settings, max tokens, timeout, cold or warm server, other load on the Mac,
  thermal state and power source; unknown fields listed. Later changes to the machine file do
  not change past comparisons.

## 7. The parallel pipeline

Permanent, alongside ordinary work; it keeps the factory aligned with what comes out.
**Lab** has its own workspace and can run as a separate web app. A research agent can
propose a question, discover candidate models or tools, select representative tasks and
run comparisons through the Factory CLI. It records the hypothesis, setup, results and
recommendation. A recommendation can be adopted as a machine default through an explicit
action in Preferences. The development supervisor owns the plan and deliveries of a
project. Lab owns the experiments that inform tool and model choices.

- Separate the **task shape** (small change to an existing file, new module, open bug) from
  the **presentation** (dictated diff, short spec, open request).
- A fixed replay set per shape and presentation, with pinned base, spec, checks and the
  incumbent profile; plus a sample of fresh factory work as it happens.
- A new model, runtime, tool or machine: screen on a few relevant cards, repeat the promising
  profiles on the full relevant set, confirm on fresh work, then change the default for that
  kind of work on that machine. Inconclusive: the incumbent stays.
- Evaluate on the machine that will run the profile.

## 8. What exists today, and where it goes

| today | goes to |
|---|---|
| `llmdev/registry.py`, `server.py`, `system.py`, `fit.py`, `pull.py`, `bench.py`, `lab.py` | factory, `llm-dev models`; `models.toml` becomes the machine file |
| `llmdev/runner.py`, `cards.py`, `metrics.aider_stats` | factory, behind `attempt run`, run folder given by the attempt, worktree runs |
| `bin/tokens` | factory, `cost import` |
| `llmdev/dashboard_web.py`, `dashboard.html`, `dashboard.py` | factory, rebuilt around requests (server, token, closed actions, machine panel reused) |
| `bin/batch` | replaced by `attempt run --repeat` |
| `bin/study`, `bin/experiment`, `evals/`, `llmdev/evals.py`, `docs/STUDY-2026-11.md`, `docs/EXPERIMENT-DELEGATION.md`, `runs/study-*`, `runs/experiment-delegation/` | parallel pipeline |
| `docs/PLAN.toml`, StudioPilot paths, `CONTEXT.md` StudioPilot history | StudioPilot |
| `AGENTS.md`, `SUPERVISOR.md` | factory, generic wording; StudioPilot lessons move to its repo |

## 9. Steps

**Step 0, done 2026-11-12, waiting for Codex's review.** The delegation run 080-083 on the
current tools, made honest: the worker writes into a folder given by the caller and only that
folder is read; every state change names the card and step it expects; Andrew names the
approved commit, checked to belong to the card; the two small tasks fixed before any result;
measures with first run and replica apart, estimates labelled, and an immutable profile per
worker run; the outcome rule of `docs/EXPERIMENT-DELEGATION.md`. Tests in
`tests/test_experiment.py`.

**Step 1, the store and the core CLI**, in an isolated checkout with fake workers, in
parallel with the delegation run: `llmdev/work.py` (records, store, locks, versions,
activity), `llmdev/gitops.py` (worktree at a revision, patch, delivery commit and ref, checks
at a revision, reconcile), `bin/llm-dev` with `project init`, `request create|show|list|
pause|resume`, `attempt start|run|finish|show`, `deliver`, `approve|reject`, `review`. Done
when: unit tests on a temporary Git repository with a fake worker (stale version, approve on a
wrong or superseded revision, an attempt found by id after a restart, an interrupted attempt,
an orphan ref) pass; one real run on a small sample repository reaches an approved delivery
when the Mac is free; a new terminal gets the whole story from `request show`; no personal
path in the factory code (a test greps for it).

**Step 2, a real supervisor on a second repository** (Codex or Claude), end to end through the
CLI: the acceptance test of section 10. Only then:

**Step 3, the development app.** Extend the existing Work screen with first launch,
project drafts and confirmed local creation. Wire one supervisor into the app and
demonstrate the path from an idea to a checked delivery. Add opening or cloning an
existing repository and the second supervisor integration against the same flow.

**Step 4, the pipeline on the CLI**; if the interface held, it moves to `llm-dev-lab`.

**Step 5, GitHub**, only if the factory proved useful on Andrew's work: English README,
`models.example.toml`, generic `AGENTS.md`.

## 10. Acceptance test

Start with an empty project list. Describe a small app in natural language, answer a
clarifying question and confirm a local folder. Verify that the app creates the repository
and saves the brief, the supervisor delegates a task to a local worker, and the checked
delivery remains visible after reload. Exercise the existing repository path separately.
In Lab, start a comparison of two profiles on a fixed task and verify that the result
can be consulted independently of development work.

## 11. Decided

Store in `~/.llm-dev`; delivery as a commit under `refs/llm-dev/<request>/<delivery>`
(review with `git show` or a detached worktree; a normal branch only when publishing); the
development app starts with one supervisor integration and a local web interface.
The pipeline can move into its own repository after step 4.
