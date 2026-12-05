# Supervisor contract

This is the active contract. Historical cards, experiment notes, remembered model preferences
and archived guides do not change it.

## What the supervisor supplies

A task is a JSON file with a natural-language goal and acceptance description.
Supply acceptance check commands in the request or register defaults externally with
`llm-dev configure-project`. The client repository contains its normal project files.
The worker writes the implementation and its tests.
Do not include solution code, implementation pseudocode, exact replacement bodies or a sequence
that solves the algorithm for the worker. Existing public interfaces and behavioral constraints
remain valid requirements.

Required fields are goal (nonempty text) and checks (nonempty list of commands, either
in the task or in external project defaults). Optional fields are acceptance, context,
allowed_paths, protected_paths and setup. Agent instruction files and directories are always
protected. The request can add protected paths and restrict allowed paths.
Project setup commands run only when explicitly configured; the engine does not install tools
or download model weights automatically. Managed runtimes use offline model loading.

An already running server is reused only by an explicitly unmanaged profile; the engine does not infer its settings from its model name.

The source repository must have a commit and be clean. The engine clones its recorded commit;
uncommitted source work is refused rather than silently omitted.

## Commands

| Command | Behavior |
|---|---|
| llm-dev submit --repo PATH --request task.json | Accept a task and return its ID immediately |
| llm-dev run --repo PATH --request task.json | Execute synchronously and return JSON |
| llm-dev status [TASK] | Read current or final task state (default: newest task) |
| llm-dev wait [TASK] --timeout SECONDS | Wait without spending supervisor dialogue turns |
| llm-dev cancel TASK | Request cancellation, including queued tasks |
| llm-dev events [TASK] | Read structured progress events |
| llm-dev list / watch [TASK] / stats | Human views: tasks, live progress, time and tokens |
| llm-dev configure-project --repo PATH --check COMMAND | Register external check defaults; repeat --check for multiple commands |
| llm-dev review TASK --decision approve --note TEXT | Record the supervisor's review |
| llm-dev apply TASK | Apply an approved patch only if the source is unchanged and clean |
| llm-dev profiles | Inspect the complete selected profile |
| llm-dev doctor | Inspect prerequisites without starting a model |
| llm-dev resource --label LABEL -- COMMAND | Run a local workload under the shared resource lock |
| llm-dev resource-status | Inspect the shared resource lock |
| llm-dev adopt candidate.toml | Explicitly adopt a validated candidate profile |
| llm-dev rollback | Restore the saved previous profile |

The global --state option chooses a task/artifact directory. Production and laboratory use
different state directories. An explicitly supplied --profile-file is an experimental override;
it never changes production. An OS-held resource lock is shared across namespaces through the
installed engine; LLMDEV_RESOURCE_LOCK can choose another common path.

## Waiting for execution

After submission, follow the returned task ID with `status`, `watch`, or `wait`.
A task can start as `queued` and move to `waiting_for_resource` before execution.
The engine serializes participating GPU workloads across development and laboratory
state directories. Tasks run in submission order within their class; normal jobs go ahead
of waiting experimental jobs. `list` shows the tasks and their states; the display order
is independent of dispatch.

A render run as part of a managed task shares its execution slot. Keep it attached
to that task until it finishes. Work launched independently of LLM Dev can still use
the GPU. The lab decides which measurements are suitable for comparison.

## Results and decisions

Task states include queued, waiting_for_resource, preparing, starting_model, running, checking, finalizing,
needs_input, awaiting_review, approved, rejected, failed, cancelled and interrupted.
Progress is local; supervisors need not poll repeatedly or read a full transcript. Normal replies are compact; --details on run/submit/status/wait includes full measurement records for the laboratory.

awaiting_review means the configured checks and path/commit policy passed. It is not approval,
proof of complete correctness or proof that delegation was efficient. A nonzero harness exit
is recorded separately and must be considered in review. Empty patches are explicit.
The final worker report can return questions; missing structured reporting is marked unavailable.

The public artifacts map contains patch, workspace (for independent post-run validation), event and log locations; consumers must use those returned paths rather than infer a storage layout.

The result includes the source commit, frozen request/profile hashes, attempts, checks, logs,
patch, usage availability and partial memory information. OpenCode/Qwen usage is parsed when a
supported structured record is present; absent usage is null. Aider transcript figures are
rounded estimates. Attempt counters are retained, including interrupted attempts.
Native GPU memory peaks and token-generation latency are not inferred from these partial
measurements.

supervisor_usage holds frontier tokens attributed from local Claude Code and Codex transcripts
that name the task: from the human turn that led to its first mention to its last mention.
It is refreshed at review, apply and stats. Tasks handled together share responses
(shared_with); summaries count each response once. Subagent transcripts and work after the last
mention are not counted. No savings are claimed without a comparison against the same work done
directly.

## Boundaries

The worker receives a clean HOME/configuration directory and no inherited cloud API credentials.
It retains the project's own instructions. A Git clone and clean configuration are not an OS
security sandbox: the process executes with the host user's filesystem permissions. Use trusted
repositories and configured check commands. Existing test changes still require independent review.
The engine does not claim that code never reaches a supervisor's cloud session.

No automatic commit, merge or production promotion occurs. Approval and application are separate.
No product process reads laboratory reports to decide how to execute a task.
