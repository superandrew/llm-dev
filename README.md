# llm-dev

Local models write software on a Mac. A project hands over a spec (`WORKSHOP.md`); a supervisor
(Claude, Codex) turns it into short cards (`SUPERVISOR.md`); a local model writes the code of
each card through a harness (Aider, OpenCode, Qwen Code); the supervisor reviews every diff.
Engines: splash, llama.cpp `llama-server`, MLX `mlx_lm.server`, Ollama.
Python >= 3.11, standard library only. Parts and boundaries: `DESIGN.md`.

Start from `CONTEXT.md` (state and open questions) and `docs/ROUTING.md` (which model does which
job, the only place that names one).

## Quick start

    bin/llm list                                     # models, then the roles
    REPO=~/code/x SRC=$PWD/work/x bin/batch 01 02   # run a project's cards (WORKSHOP.md)
    bin/llm eval cron --model NAME                   # measure a model
    bin/gpu status                                   # who holds the Mac

## Commands

`bin/llm`:

| Command | What it does |
|---|---|
| `list` | models and roles in `models.toml` |
| `which NAME` | the model a role (or a model name) resolves to |
| `serve NAME`, `stop NAME`, `status [NAME]` | model servers |
| `bench NAME` | one prefill and decode measure |
| `sweep NAME`, `results` | prefill, decode and load over growing prompts |
| `fit NAME`, `add NAME ...`, `pull NAME` | check, register, download a model |
| `run CARD --model NAME [--harness H]` | a harness works on a card, then the checks run |
| `runs` | table of card runs |
| `eval NAME --model M [--harness H]` | a card in a throwaway repo, scored by hidden tests |
| `evals` | table of evals |

Scripts in `bin/`:

| Script | What it does |
|---|---|
| `batch CARD...` | Workshop: runs cards one by one on a project's repo, commits the green ones |
| `study` | Lab: replays real cards and evals with several models and compares them |
| `gpu run LABEL -- CMD` | one heavy job at a time (models, batches, renders); `batch` and `study` use it |
| `tokens` | cloud and local tokens spent on a piece of work |

## How a run is judged

- `run` saves `aider.md` (`agent.log` for an agent), `diff.patch` and `meta.json` in `runs/<time>-<card>/`.
- `passed` is true only when every check returns 0, Aider did not time out, no `edit` file is
  empty (`empty_files`) and no file outside `edit` changed (`stray_files`). Before the checks the
  runner removes trailing spaces from the `edit` files and lists them in `stripped_files`.
- `llm_errors` lists the model or server errors found in the Aider history: a run with errors
  is a broken server, not a weak model.
- Checks run with a CPU limit of 120 s per process (`ulimit -t`) and a wall limit of 300 s, hidden
  tests with the same wall limit: code with an endless loop fails instead of hanging the run.
