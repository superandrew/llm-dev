+++
id = "027"
title = "Agents get a large output cap and a long request timeout"
edit = ["llmdev/runner.py", "tests/test_runner.py"]
read = ["AGENTS.md"]
checks = ["python3 -m unittest tests.test_runner -v", "python3 -m unittest discover -s tests -v", "python3 -m py_compile llmdev/runner.py", "grep -q 'QWEN_CODE_MAX_OUTPUT_TOKENS' llmdev/runner.py", "grep -q 'QWEN_CODE_API_TIMEOUT_MS' llmdev/runner.py", "git --no-pager diff --check HEAD"]
commit = "fix: agents get a 131072-token output cap and a 1-hour request timeout, recorded in meta.json"
edit_format = "diff"
+++

# 027 - Output cap and request timeout for the agents

Cause: `agent_command` sets neither an output cap nor a timeout, so the agents use their
defaults. Qwen Code caps output at 32K tokens, treats a cut answer (`finish_reason=length`) as a
failure and sends the whole request again; OpenCode stops after a long answer without writing the
file. Reasoning models think 50-110K tokens on our evals, so 2 runs of 3 last night produced no
code (E13, F7).

Do, in `llmdev/runner.py`:
- two module constants: `AGENT_MAX_OUTPUT_TOKENS = 131072` and `AGENT_TIMEOUT_MS = 3_600_000`;
- `agent_command("qwen", ...)` returns the environment `QWEN_CODE_MAX_OUTPUT_TOKENS` and
  `QWEN_CODE_API_TIMEOUT_MS` set to them (as strings);
- `agent_command("opencode", ...)`: in the config, the provider options get `"timeout":
  AGENT_TIMEOUT_MS`, and the model entry gets `"limit": {"context": m.ctx, "output":
  AGENT_MAX_OUTPUT_TOKENS}`;
- `meta` (the dict written to meta.json) gets `"agent_max_output_tokens"` and
  `"agent_timeout_ms"` for the agent harnesses, None for `aider`.

Tests in `tests/test_runner.py`, next to `test_agent_command_qwen` and
`test_agent_command_opencode`: the qwen environment has both values; the opencode config (JSON in
`OPENCODE_CONFIG_CONTENT`) has the timeout and the limit with the model's ctx.
