+++
id = "e16-A"
title = "A run says why it ended; a card without checks is refused"
edit = ["llmdev/runner.py", "llmdev/cards.py", "tests/test_runner.py"]
read = ["AGENTS.md"]
checks = ["python3 -m unittest tests.test_runner -v", "python3 -m unittest discover -s tests", "python3 -m py_compile llmdev/runner.py llmdev/cards.py", "grep -q 'harness_returncode' llmdev/runner.py", "git --no-pager diff --check HEAD"]
commit = "feat: meta.json says why a run ended, records the harness exit code, unique run folders; cards need checks"
edit_format = "diff"
+++

# e16-A - A run says why it ended

Cause: `meta.json` has a `passed` boolean and several flags, so a reader must rebuild why a red
run failed. `cards.parse` accepts an empty `checks` list, and then the run is green with nothing
checked. The harness exit code is stored as `aider_returncode` also for the agent harnesses, and
it must not decide the result: 2 of 22 agent runs on 4-5 Dec exited 1 with every check green.
And two runs of one card in the same second write into the same run folder.

Do:
- `llmdev/cards.py`: a card whose checks are empty is refused when it is read, with a message
  that says so.
- `llmdev/runner.py`: `meta` gets `outcome`, saying why the run ended: it timed out; or edit
  files are empty or other files changed; or a check failed; or it passed. The values are
  `timed_out`, `bad_files`, `checks_failed`, `passed`, checked in that order. `passed` stays and is
  true exactly when the outcome is `passed`.
- `meta` gets `harness_returncode` for every harness; `aider_returncode` stays for old readers.
  Neither decides the outcome.
- A run never reuses a run folder, also when two processes start at the same moment: the second
  one gets the same name with `-2`, then `-3`.

Tests in `tests/test_runner.py`, with the fakes for `run` and `now` used by the existing
`run_card` tests:
- a card with no checks is refused;
- one test per outcome, including a harness that exits 1 while every check is green (outcome
  `passed`, the exit code recorded) and a harness that times out;
- a file that appears outside `edit` after the harness ran gives `bad_files` and is listed;
- two runs of one card at the same fixed time get two different folders, both with a `meta.json`.
