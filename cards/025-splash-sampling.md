+++
id = "025"
title = "Aider does not force temperature 0 on splash models"
edit = ["llmdev/runner.py", "tests/test_runner.py"]
read = ["AGENTS.md", ".aider.model.settings.yml", "llmdev/registry.py"]
checks = ["python3 -m unittest tests.test_runner -v", "python3 -m unittest discover -s tests -v", "python3 -m py_compile llmdev/runner.py", "grep -q 'use_temperature: false' llmdev/runner.py", "grep -q 'model-settings.yml' llmdev/runner.py", "git --no-pager diff --check HEAD"]
commit = "fix: splash models get their published sampling, not Aider's temperature 0"
edit_format = "diff"
+++

# 025 - Aider does not force temperature 0 on splash models

Aider sends `temperature=0` to every model it has no settings for. Splash applies the model's
published sampling (temperature, top_p, top_k) only when a request sets none, so our splash
models always ran greedy. Greedy decoding makes reasoning models loop: on the `cron` eval Qwen4
wrote the same function 159 times. Aider reads per-model settings from a YAML file passed with
`--model-settings-file`; `use_temperature: false` stops it sending a temperature.

## llmdev/runner.py

1. Add this function right above `def aider_command(`:

```python
def model_settings(m: Model, model_str: str) -> str | None:
    """Aider model settings for a model, or None when Aider's defaults are fine.

    Splash applies the model's published sampling when a request sets none, so Aider
    must not send its default temperature 0: greedy decoding makes reasoning models loop.
    """
    if m.backend != "splash":
        return None
    return f"- name: {model_str}\n  use_temperature: false\n"
```

2. In `aider_command`, replace

```python
    cmd = [
        "aider",
        "--model", model_str,
    ]
```

with

```python
    cmd = [
        "aider",
        "--model", model_str,
    ]

    if model_settings(m, model_str) is not None:
        settings_path = os.path.join(os.path.dirname(history_path), "model-settings.yml")
        cmd.extend(["--model-settings-file", settings_path])
```

3. In the function that runs a card (the one with `run_dir = os.path.join(runs_dir, ...)`),
   replace

```python
        cmd, env = aider_command(card, m, base_url, history_path, message)
```

with

```python
        cmd, env = aider_command(card, m, base_url, history_path, message)
        settings = model_settings(m, aider_model(m, base_url)[0])
        if settings is not None:
            with open(os.path.join(run_dir, "model-settings.yml"), "w") as f:
                f.write(settings)
```

## tests/test_runner.py

Add `model_settings` to the names imported from `llmdev.runner`. Add these three methods to
the class that holds `def test_aider_command_llama(self):`, right after that method, indented
like it:

```python
    def test_model_settings_splash(self):
        from llmdev.registry import Model
        m = Model(name="s", backend="splash", model="local/s", ctx=4096, port=8093)
        self.assertEqual(model_settings(m, "openai/local/s"),
                         "- name: openai/local/s\n  use_temperature: false\n")

    def test_model_settings_other_backends(self):
        from llmdev.registry import Model
        m = Model(name="l", backend="llama", model="x", ctx=4096, port=8080)
        self.assertIsNone(model_settings(m, "openai/x"))

    def test_aider_command_splash_settings_file(self):
        from llmdev.registry import Model
        card = Card(path="cards/001.md", id="001", title="Test", edit=("file1.py",),
                    read=(), checks=(), commit="feat: test")
        m = Model(name="s", backend="splash", model="local/s", ctx=4096, port=8093)
        cmd, env = aider_command(card, m, "http://127.0.0.1:8093/v1", "runs/x/aider.md")
        i = cmd.index("--model-settings-file")
        self.assertEqual(cmd[i + 1], os.path.join("runs/x", "model-settings.yml"))
        llama = Model(name="l", backend="llama", model="x", ctx=4096, port=8080)
        cmd, env = aider_command(card, llama, "http://127.0.0.1:8080/v1", "runs/x/aider.md")
        self.assertNotIn("--model-settings-file", cmd)
```

If `tests/test_runner.py` does not import `os` yet, add `import os` at the top.
