# Workshop: how a project asks llm-dev for work

For whoever works on another project (StudioPilot, a song video, anything) and wants local models
to write the code. The project gives a **spec**; everything after it (cards, models, engines,
harnesses, runs) belongs to llm-dev and is not written down in the project.

## The spec (lives in the project)

A short Markdown file in the project's repo, where the project keeps its plans. It says:

- **Goal**: what must exist or change when it is done, in the project's own words.
- **Why**: the problem it solves, with the evidence (a bug, a user request, a measure).
- **Constraints**: the project's rules the code must keep (its `AGENTS.md`, style, APIs that may
  not change), and the files that show how things are done there.
- **Acceptance**: how to tell it works. The project's own commands (test suite, smoke checks) and
  the cases that must hold, with inputs and expected results where they are known.
- **Kind of work**, only when it is not plain code: `scene` for a video scene. Never a model.

A spec does not say how to split the work, which files each step edits, or what the code looks
like. If something is delicate enough that the code itself matters, say what makes it delicate.

## What llm-dev does with it

The supervisor (usually the same Claude session, from whatever folder) reads `SUPERVISOR.md` and:

1. splits the spec into cards in `~/code/llm-dev/work/<project>/` (not committed: llm-dev holds no
   project content), writing the delicate parts itself;
2. runs them on the project's repo or its sandbox clone:

        REPO=<repo or clone> SRC=~/code/llm-dev/work/<project> ROLE=<kind> ~/code/llm-dev/bin/batch 01 02

   `bin/batch` takes the Mac through `bin/gpu`, commits green cards in `REPO` and keeps red ones as
   patches; the tree must be clean and untouched while it runs;
3. reviews every diff, runs the spec's acceptance, and reports against the spec: what is done,
   what is not, what was not checked.

The project's history keeps the spec and the commits. How the code was obtained stays in llm-dev
(`runs/`, `docs/EXPERIMENTS.md`).

## Still to do (redesign)

`bin/batch` still defaults to StudioPilot's paths and copies each card into
`REPO/docs/tasks/local/`; both should move out of the project.
