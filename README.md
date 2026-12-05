```text
 .-----------.
 | o  o  o   |        ____   _       __   ______   _   __
 |-----------|       / __ \ | |     / /  / ____/  / | / /
 |  .-----.  |      / / / / | | /| / /  / __/    /  |/ /
 |  | + - |  |     / /_/ /  | |/ |/ /  / /___   / /|  /
 |  '-----'  |     \____/   |__/|__/  /_____/  /_/ |_/
 '-----------'
```

*Fresh patches, baked locally.*

Owen is a local engine that carries out software tasks for Claude, Codex or a human.
Give it a goal and a repository. It selects a configured local worker, works in an isolated
Git clone, runs acceptance checks and returns a patch for review. It does not write into the
source repository until a reviewed patch is explicitly applied.

## Start here

- Start with the [five-minute guide in English](docs/GUIDE.md) or [the Italian version](docs/MANUALE.md).
- Product use and JSON contract: [docs/CONTRACT.md](docs/CONTRACT.md).
- Architecture and folder map: [DESIGN.md](DESIGN.md).
- Current operational limits: [CONTEXT.md](CONTEXT.md).
- Tests: python3 -B -m unittest discover -s tests -v.

The installed entry point is llm-dev; llm-dev contract returns the public contract without reading this repository. Use doctor to inspect installed tools and the selected profile.
To follow the work: llm-dev watch shows the newest active task live (files changed, worker actions,
local model tokens); llm-dev stats lists all tasks with time, outcome, local tokens and the
frontier tokens of the supervisor that handled them (from local transcripts). No view claims savings.
The default profile is provisional: it is not a claim of superiority or frontier token savings.

When the execution slot is busy, Owen handles the wait. Keep the ID returned by
`llm-dev submit` and use `llm-dev status TASK` or `llm-dev wait TASK`.
`waiting_for_resource` means the task is waiting for its turn to run. Tasks run in submission
order within their class; normal jobs go ahead of experimental ones. See the [public
contract](docs/CONTRACT.md#waiting-for-execution).

## Folder map

| Path | Purpose |
|---|---|
| bin/llm-dev | Public command for supervisors |
| llmdev/engine.py | Task lifecycle, workspace, verification, review and patch delivery |
| llmdev/harnesses.py | OpenCode, Qwen Code and Aider |
| llmdev/runtimes.py | Local model lifecycle and identity checks |
| llmdev/config.py | Complete execution profiles |
| llmdev/monitor.py | Views for humans: list, watch and stats |
| llmdev/frontier.py | Supervisor tokens attributed to tasks from local transcripts |
| models.toml | Model catalogue |
| profiles.toml | Selected production execution profile |
| state/tasks/ | Requests, frozen profiles, events, logs, patches and results |
| tests/ | Tests of the engine, not model benchmarks |

**Owen Lab** lives in the separate `llm-dev-lab` repository and uses the public interface.
This product imports no laboratory module, benchmark, experiment note or promotion history.
A future dashboard can use the same commands and structured task results.
