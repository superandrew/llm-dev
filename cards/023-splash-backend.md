+++
id = "023"
title = "Splash backend"
edit = ["llmdev/registry.py", "llmdev/server.py", "llmdev/runner.py", "models.toml", "tests/test_registry.py", "tests/test_server.py", "tests/test_runner.py"]
read = ["AGENTS.md", ".aider.model.settings.yml"]
checks = ["python3 -m unittest tests.test_registry tests.test_server tests.test_runner -v", "python3 -m unittest discover -s tests -v", "python3 -m py_compile llmdev/registry.py llmdev/server.py llmdev/runner.py", "python3 -c \"from llmdev import registry; m = registry.load('models.toml')['qwen38-splash']; assert m.backend == 'splash' and m.model == 'local/qwen38-splash' and m.port == 8093\"", "git --no-pager diff --check HEAD"]
commit = "feat: splash backend and the qwen38-splash model"
edit_format = "diff"
+++

# 023 - Splash backend

Splash (`brew install incoai/tap/splash`) is an inference server for Apple silicon with an
OpenAI-compatible API and speculative decoding. On the same Qwen3.8 27B MLX 4-bit weights it
decodes 3-5 times faster than `mlx_lm.server`. It serves one model under one id and refuses
requests that name another id, so for this backend `model` is that id (the value of
`splash serve --model`), not a path. A local weights folder goes in `args` after `--model-dir`;
`~` in `args` is expanded for this backend only.

## llmdev/registry.py

`BACKENDS = ("ollama", "llama", "mlx")` becomes `BACKENDS = ("ollama", "llama", "mlx", "splash")`.
Nothing else changes: `model` is not expanded for `splash`.

## llmdev/server.py

In `build_command`, before the final `else:` add:

        elif m.backend == "splash":
            cmd = [
                "splash", "serve",
                "--model", m.model,
                "--host", m.host,
                "--port", str(m.port),
                "--max-context", str(m.ctx),
            ]
            cmd.extend(os.path.expanduser(a) for a in m.args)

## llmdev/runner.py

In `aider_model`, the line `elif m.backend in ("llama", "mlx"):` becomes
`elif m.backend in ("llama", "mlx", "splash"):`.

## models.toml

Append at the end of the file (after the `gpt-oss-120b-gguf-128k` block, one empty line before):

    # Splash serves the qwen38-mlx weights with its DFlash2 draft (downloaded by splash on first start).
    [models.qwen38-splash]
    backend = "splash"
    model = "local/qwen38-splash"
    ctx = 65536
    port = 8093
    args = ["--model-dir", "~/models/mlx/Qwen3.8-27B-MLX-4bit", "--language-only", "--reasoning-effort", "none", "--idle-release", "off", "--no-webui"]

## Tests

In `tests/test_registry.py`, a method of the existing test class, next to
`test_tilde_not_expanded_for_ollama` and written like it:

    def test_splash_backend_model_kept(self):
        toml = """
    [models.test]
    backend = "splash"
    model = "local/qwen"
    ctx = 4096
    port = 8093
    """
        path = self._write_toml(toml)
        registry = load(path)
        model = registry["test"]
        self.assertEqual(model.backend, "splash")
        self.assertEqual(model.model, "local/qwen")

(inside the triple-quoted string the TOML lines start at column 0, as in the tests next to it.)

In `tests/test_server.py`, a method of `TestBuildCommand`, after `test_mlx_command`:

    def test_splash_command(self):
        m = Model(
            name="test",
            backend="splash",
            model="local/qwen",
            ctx=65536,
            port=8093,
            host="127.0.0.1",
            args=("--model-dir", "~/models/x", "--language-only"),
        )
        cmd, env = build_command(m)
        self.assertEqual(cmd, [
            "splash", "serve",
            "--model", "local/qwen",
            "--host", "127.0.0.1",
            "--port", "8093",
            "--max-context", "65536",
            "--model-dir", os.path.expanduser("~/models/x"),
            "--language-only",
        ])
        self.assertEqual(env, {})

In `tests/test_runner.py`, a method of `TestAiderModel`, after `test_mlx_model`:

    def test_splash_model(self):
        from llmdev.registry import Model
        m = Model(
            name="test",
            backend="splash",
            model="local/qwen",
            ctx=65536,
            port=8093,
        )
        model_str, env = aider_model(m, "http://127.0.0.1:8093/v1")
        self.assertEqual(model_str, "openai/local/qwen")
        self.assertEqual(env, {
            "OPENAI_API_BASE": "http://127.0.0.1:8093/v1",
            "OPENAI_API_KEY": "local",
        })
