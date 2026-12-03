+++
id = "024"
title = "Roles: pick a model by the job it does"
edit = ["llmdev/registry.py", "llmdev/cli.py", "models.toml", "bin/batch", "tests/test_registry.py", "tests/test_cli.py"]
read = ["AGENTS.md", ".aider.model.settings.yml", "bin/llm", "bin/study"]
checks = ["python3 -m unittest tests.test_registry tests.test_cli -v", "python3 -m unittest discover -s tests -v", "python3 -m py_compile llmdev/registry.py llmdev/cli.py", "test \"$(bin/llm which card)\" = qwen38-mlx", "test \"$(bin/llm which qwen38-mlx)\" = qwen38-mlx", "zsh -n bin/batch", "grep -q 'MODEL=${MODEL:-card}' bin/batch", "git --no-pager diff --check HEAD"]
commit = "feat: roles in models.toml; bin/batch uses the role card"
edit_format = "diff"
+++

# 024 - Roles: pick a model by the job it does

Projects (bin/batch, the video projects) name a model directly, so switching engine means
editing several places. A role names a job (`card`, `card-small`, `reasoning`, `agent`); the
`[roles]` table of `models.toml` says which model does it. Every command that takes a model name
also takes a role, because `registry.get` resolves it.

## llmdev/registry.py

1. Below `class RegistryError(Exception): ...` add:

        class Registry(dict):
            """Models by name, plus roles: role name -> model name."""

            def __init__(self, models=(), roles=None):
                super().__init__(models)
                self.roles = dict(roles or {})

2. In `load`, the final `return registry` becomes:

        roles = data.get("roles", {})
        if not isinstance(roles, dict):
            raise RegistryError("roles must be a table")
        for role, target in roles.items():
            if role in registry:
                raise RegistryError(f"roles.{role}: a model has the same name")
            if target not in registry:
                raise RegistryError(f"roles.{role}: unknown model '{target}'")

        return Registry(registry, roles)

3. In `get`, the first line of the body becomes `name = getattr(registry, "roles", {}).get(name, name)`,
   before the existing `if name not in registry:`.

## llmdev/cli.py

1. In `_dispatch`, inside the `if args.command == "list":` branch, after its `for` loop (same
   indentation as the `for`):

            for role, target in sorted(registry_data.roles.items()):
                print(f"role {role} -> {target}")

2. Right after that `list` branch, a new branch:

        elif args.command == "which":
            print(registry.get(registry_data, args.name).name)

3. In `main`, after the two lines of the `list` parser:

        # which
        which_parser = subparsers.add_parser("which", help="Print the model a role or model name resolves to")
        which_parser.add_argument("name", help="Role or model name")

## models.toml

After the `[defaults]` table (after its `host = ...` line, one empty line before) add:

    # Which model does which job. Change a role only after bin/study confirms it (docs/ROUTING.md).
    [roles]
    card = "qwen38-mlx"
    card-small = "qwen-coder-next-mlx6"
    reasoning = "gpt-oss-120b-gguf-128k"
    agent = "gpt-oss-120b-gguf-128k"

## bin/batch

1. In the header comment, `MODEL (default qwen38-mlx, see docs/STUDY-2026-11.md),` becomes
   `MODEL (a model or a role of models.toml, default the role card),`.
2. `MODEL=${MODEL:-qwen38-mlx}` becomes these two lines:

        MODEL=${MODEL:-card}
        MODEL=$("$LAB/bin/llm" which "$MODEL") || exit 1

## Tests

In `tests/test_registry.py`, three methods of `TestRegistry`, after `test_get_returns_model`,
written like `test_get_unknown_name_lists_available_names` (TOML at column 0 inside the string):

- `test_role_resolves`: TOML with `[models.model-a]` (`backend = "ollama"`, `model = "a"`,
  `ctx = 4096`, `port = 1234`) and then `[roles]` with `card = "model-a"`. After `load`:
  `get(registry, "card").name` equals `"model-a"`, and `"card" not in registry` is true.
- `test_role_unknown_model`: same model, `[roles]` with `card = "nope"`. `load` raises
  `RegistryError` whose text contains `"roles.card: unknown model 'nope'"`.
- `test_role_same_name_as_model`: same model, `[roles]` with `model-a = "model-a"`. `load`
  raises `RegistryError` whose text contains `"roles.model-a: a model has the same name"`.

In `tests/test_cli.py`, two methods of `TestCLI`, after `test_list`:

    def test_which_role(self):
        with open(self.tmp / "models.toml", "a") as f:
            f.write('\n[roles]\ncard = "m1"\n')
        with patch("llmdev.cli.ROOT", self.tmp):
            f_out = io.StringIO()
            with redirect_stdout(f_out):
                ret = main(["which", "card"])
            self.assertEqual(ret, 0)
            self.assertEqual(f_out.getvalue().strip(), "m1")

    def test_list_shows_roles(self):
        with open(self.tmp / "models.toml", "a") as f:
            f.write('\n[roles]\ncard = "m1"\n')
        with patch("llmdev.cli.ROOT", self.tmp):
            f_out = io.StringIO()
            with redirect_stdout(f_out):
                ret = main(["list"])
            self.assertEqual(ret, 0)
            self.assertEqual(f_out.getvalue().strip().splitlines(),
                             ["m1 ollama m1-model 4096 11434", "role card -> m1"])
