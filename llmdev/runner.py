import hashlib
import json
import os
import re
import subprocess
from datetime import datetime

from llmdev.cards import Card
from llmdev.registry import Model

CHECK_CPU_S = 120
CHECK_TIMEOUT_S = 300

AGENT_MAX_OUTPUT_TOKENS = 131072
AGENT_TIMEOUT_MS = 3_600_000

RUN_OUTCOMES = ("passed", "checks_failed", "timed_out", "bad_files")

def limited(cmd: str) -> str:
    """Prefix a shell command with a CPU time limit that its children inherit."""
    return f"ulimit -t {CHECK_CPU_S}; {cmd}"


TEST_TAIL_LINES = 120


def tail_output(cmd: str, lines: int = TEST_TAIL_LINES) -> str:
    """Run a shell command, keep its exit status, print only its last lines.

    Aider puts the whole output of a failing --test-cmd in the chat, at every
    round: `unittest discover -v` prints one line per test plus every
    traceback, so a red card's context grew to ~160k tokens and killed
    mlx_lm.server (Metal out of memory). The failures and the summary are at
    the end of the output, so the tail is what the model needs.
    """
    return ('out=$(mktemp); ( ' + cmd + ' ) > "$out" 2>&1; rc=$?; '
            f'tail -n {lines} "$out"; rm -f "$out"; exit $rc')


BASE_FLAGS = [
    "--no-auto-commits",
    "--no-gitignore",
    "--no-suggest-shell-commands",
    "--no-detect-urls",
    "--no-check-update",
    "--analytics-disable",
    "--no-show-model-warnings",
    "--map-tokens", "0",
    "--no-pretty",
    "--yes-always",
    "--timeout", "900",
]

LLM_ERROR_PREFIXES = ("litellm.", "Empty response received from LLM")
HARNESSES = ("aider", "qwen", "opencode")


def agent_message(card: Card) -> str:
    """Build the prompt for a tool-calling agent."""
    return (f"Implement card {card.id} as written in {card.path}. Follow AGENTS.md. "
            "Read the files the card lists under read. Edit only: "
            + ", ".join(card.edit) + ". Create no other file. When you are done, run "
            "these checks and fix the code until they all pass: "
            + " && ".join(card.checks) + ". Do not commit. No line may end with spaces.")


def agent_command(harness: str, m: Model, base_url: str, message: str) -> tuple[list[str], dict]:
    """Build the command and environment of a tool-calling agent."""
    if harness == "qwen":
        cmd = ["qwen", "--auth-type", "openai", "--openai-base-url", base_url,
               "--openai-api-key", "local", "--model", m.model,
               "--approval-mode", "yolo", message]
        env = {
            "QWEN_CODE_MAX_OUTPUT_TOKENS": str(AGENT_MAX_OUTPUT_TOKENS),
            "QWEN_CODE_API_TIMEOUT_MS": str(AGENT_TIMEOUT_MS),
        }
        return cmd, env
    if harness == "opencode":
        config = {
            "provider": {
                "local": {
                    "npm": "@ai-sdk/openai-compatible",
                    "name": "local",
                    "options": {
                        "baseURL": base_url,
                        "apiKey": "local",
                        "timeout": AGENT_TIMEOUT_MS,
                    },
                    "models": {
                        m.model: {
                            "name": m.name,
                            "limit": {"context": m.ctx, "output": AGENT_MAX_OUTPUT_TOKENS},
                        }
                    },
                }
            },
            "autoupdate": False,
            "share": "disabled",
        }
        cmd = ["opencode", "run", "--standalone", "--model", f"local/{m.model}",
               "--auto", message]
        return cmd, {"OPENCODE_CONFIG_CONTENT": json.dumps(config)}
    raise ValueError(f"unknown harness: {harness}")


def llm_errors(text: str) -> list:
    """Return the Aider history lines that report a model or server error."""
    errors = []
    for line in text.splitlines():
        if not line.startswith("> "):
            continue
        body = line[2:].strip()
        if body.startswith(LLM_ERROR_PREFIXES):
            errors.append(body)
    return errors


def strip_trailing_spaces(repo: str, paths) -> list:
    """Remove spaces and tabs at the end of lines; return the paths that changed."""
    changed = []
    for path in paths:
        full = os.path.join(repo, path)
        if not os.path.isfile(full):
            continue
        try:
            with open(full, encoding="utf-8", newline="") as f:
                text = f.read()
        except UnicodeDecodeError:
            continue
        tidy = re.sub(r"[ \t]+(?=\r?\n|\Z)", "", text)
        if tidy != text:
            with open(full, "w", encoding="utf-8", newline="") as f:
                f.write(tidy)
            changed.append(path)
    return sorted(changed)


def aider_model(m: Model, base_url: str) -> tuple[str, dict]:
    """Return aider model string and environment variables."""
    if m.backend == "ollama":
        model_str = f"ollama_chat/{m.model}"
        env = {"OLLAMA_API_BASE": base_url.removesuffix("/v1")}
    elif m.backend in ("llama", "mlx", "splash"):
        model_str = f"openai/{m.model}"
        env = {
            "OPENAI_API_BASE": base_url,
            "OPENAI_API_KEY": "local",
        }
    else:
        raise ValueError(f"unknown backend: {m.backend}")

    return model_str, env


def default_message(card: Card) -> str:
    """Build the default message for Aider."""
    if card.edit_format == "whole":
        msg = (f"Implement card {card.id} as written. Follow AGENTS.md. Edit only: "
               + ", ".join(card.edit) + ". Output each changed file once, as its path alone on one line followed by a fenced code block with the complete file, then stop. Write no other fenced code block: any text line before a fence becomes a file name. No line may end with spaces. ")
    else:
        msg = (f"Implement card {card.id} as written. Follow AGENTS.md. Edit only: "
               + ", ".join(card.edit) + ". Output SEARCH/REPLACE blocks now. "
               "No line may end with spaces. ")
    return msg


def model_settings(m: Model, model_str: str) -> str | None:
    """Aider model settings for a model, or None when Aider's defaults are fine.

    Splash applies the model's published sampling when a request sets none, so Aider
    must not send its default temperature 0: greedy decoding makes reasoning models loop.
    """
    if m.backend != "splash":
        return None
    return f"- name: {model_str}\n  use_temperature: false\n"


def aider_command(
    card: Card,
    m: Model,
    base_url: str,
    history_path: str,
    message: str | None = None,
    read_agents: bool = True,
) -> tuple[list[str], dict]:
    """Build the aider command and environment."""
    model_str, env = aider_model(m, base_url)
    # --yes-always also answers yes to "Open URL for more info?" (token limit hit), which
    # opened a browser tab on Andrew's Mac; webbrowser runs $BROWSER, and `true` does nothing.
    env["BROWSER"] = "true"

    cmd = [
        "aider",
        "--model", model_str,
    ]

    if model_settings(m, model_str) is not None:
        settings_path = os.path.join(os.path.dirname(history_path), "model-settings.yml")
        cmd.extend(["--model-settings-file", settings_path])

    if card.edit_format:
        cmd.extend(["--edit-format", card.edit_format])

    cmd.extend(BASE_FLAGS)
    # both histories in the run folder: Aider must leave nothing in the project's repo
    cmd.extend(["--chat-history-file", history_path,
                "--input-history-file",
                os.path.join(os.path.dirname(history_path), "aider.input.history")])
    if read_agents:  # the repository's rules for the worker, when it has them
        cmd.extend(["--read", "AGENTS.md"])
    cmd.extend(["--read", card.path])

    for r in card.read:
        cmd.extend(["--read", r])

    cmd.extend(["--test-cmd", limited(tail_output(" && ".join(card.checks)))])
    cmd.extend(["--auto-test"])

    if message is None:
        message = default_message(card)

    cmd.extend(["--message", message])
    cmd.extend(card.edit)

    return cmd, env


def run_checks(checks: tuple, cwd: str, run=subprocess.run) -> list[dict]:
    """Run checks and return results."""
    results = []
    for check in checks:
        try:
            result = run(
                limited(check),
                shell=True,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=CHECK_TIMEOUT_S,
            )
            output = result.stdout + result.stderr
            if len(output) > 4000:
                output = output[-4000:]
            results.append({
                "cmd": check,
                "returncode": result.returncode,
                "output": output,
            })
        except subprocess.TimeoutExpired:
            results.append({
                "cmd": check,
                "returncode": None,
                "output": f"timeout after {CHECK_TIMEOUT_S} s",
            })
    return results


class DirtyRepoError(Exception):
    pass


def changed_paths(repo: str, run=subprocess.run) -> set:
    """Return set of changed file paths."""
    return set(status_codes(repo, run))


def status_codes(repo: str, run=subprocess.run) -> dict:
    """Return {path: two-letter git status code} for changed and untracked files."""
    result = run(
        ["git", "status", "--porcelain", "-z", "--untracked-files=all"],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    stdout = result.stdout
    items = stdout.split("\0")
    items = [item for item in items if item]
    paths = {}
    for item in items:
        if len(item) > 3 and item[2] == " ":
            paths[item[3:]] = item[:2]
    return paths


def file_digest(repo: str, path: str) -> str | None:
    """Return the sha256 of a file's content, None if it cannot be read."""
    try:
        with open(os.path.join(repo, path), "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def empty_files(card: Card, repo: str) -> list:
    """Return list of edit files that are missing or empty."""
    empty = []
    for path in card.edit:
        full_path = os.path.join(repo, path)
        if not os.path.exists(full_path) or os.path.getsize(full_path) == 0:
            empty.append(path)
    return empty


def run_card(
    card: Card,
    m: Model,
    base_url: str,
    repo: str,
    runs_dir: str,
    run=subprocess.run,
    now=datetime.now,
    extra: str = "",
    timeout_s: int = 2400,
    harness: str = "aider",
) -> dict:
    """Run a card and return metadata.

    Raises DirtyRepoError, before any harness runs, when tracked files outside
    the card's edit list already have changes.
    """
    before = status_codes(repo, run)
    dirty = sorted(p for p, code in before.items() if code != "??" and p not in card.edit)
    if dirty:
        raise DirtyRepoError(
            f"{repo} has changes outside the card's edit list, commit or stash them first: "
            + ", ".join(dirty))
    untracked = {p: file_digest(repo, p) for p, code in before.items()
                 if code == "??" and p not in card.edit}

    started = now()
    timestamp = started.strftime("%Y%m%d-%H%M%S")
    base = f"{timestamp}-{card.id}"
    run_dir = os.path.join(runs_dir, base)
    os.makedirs(runs_dir, exist_ok=True)
    suffix = 0
    while True:
        try:
            os.mkdir(run_dir)
            break
        except FileExistsError:
            suffix += 1
            run_dir = os.path.join(runs_dir, f"{base}-{suffix + 1}")

    timed_out = False
    if harness == "aider":
        history_path = os.path.join(run_dir, "aider.md")
        message = default_message(card)
        if extra:
            message += " " + extra
        cmd, env = aider_command(card, m, base_url, history_path, message,
                                 read_agents=os.path.exists(os.path.join(repo, "AGENTS.md")))
        settings = model_settings(m, aider_model(m, base_url)[0])
        if settings is not None:
            with open(os.path.join(run_dir, "model-settings.yml"), "w") as f:
                f.write(settings)
    else:
        history_path = os.path.join(run_dir, "agent.log")
        message = agent_message(card)
        if extra:
            message += " " + extra
        cmd, env = agent_command(harness, m, base_url, message)

    full_env = os.environ.copy()
    full_env.update(env)
    full_env["PWD"] = os.path.abspath(repo)

    try:
        if harness == "aider":
            result = run(
                cmd,
                cwd=repo,
                env=full_env,
                timeout=timeout_s,
            )
        else:
            with open(history_path, "w") as log:
                result = run(cmd, cwd=repo, env=full_env, timeout=timeout_s,
                             stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
    except subprocess.TimeoutExpired:
        timed_out = True
        result = type('obj', (object,), {
            'returncode': None,
            'stdout': '',
            'stderr': 'Timeout expired',
        })()

    stripped = strip_trailing_spaces(repo, card.edit)

    checks_result = run_checks(card.checks, repo, run)
    checks_green = all(r["returncode"] == 0 for r in checks_result)

    # After the checks, so files they write count too
    after = changed_paths(repo, run)
    stray = after - set(before) - set(card.edit)
    stray |= {p for p, digest in untracked.items() if file_digest(repo, p) != digest}
    stray = sorted(stray)

    # Get git diff for edit files
    add_result = run(
        ["git", "add", "-N", "--"] + list(card.edit),
        cwd=repo,
        capture_output=True,
        text=True,
    )
    diff_result = run(
        ["git", "diff", "--"] + list(card.edit),
        cwd=repo,
        capture_output=True,
        text=True,
    )
    diff_content = diff_result.stdout

    # Write diff.patch
    diff_path = os.path.join(run_dir, "diff.patch")
    with open(diff_path, "w") as f:
        f.write(diff_content)

    ended = now()

    # Write meta.json
    empty = empty_files(card, repo)
    if timed_out:
        outcome = "timed_out"
    elif empty or stray:
        outcome = "bad_files"
    elif not checks_green:
        outcome = "checks_failed"
    else:
        outcome = "passed"
    llm_errors_list = []
    if os.path.exists(history_path):
        try:
            with open(history_path, "r", encoding="utf-8", errors="replace") as f:
                history_text = f.read()
            llm_errors_list = llm_errors(history_text)
        except OSError:
            pass

    meta = {
        "card_id": card.id,
        "title": card.title,
        "model_name": m.name,
        "backend": m.backend,
        "harness": harness,
        "agent_max_output_tokens": (AGENT_MAX_OUTPUT_TOKENS
                                    if harness in ("qwen", "opencode") else None),
        "agent_timeout_ms": (AGENT_TIMEOUT_MS
                             if harness in ("qwen", "opencode") else None),
        "started": started.isoformat(),
        "ended": ended.isoformat(),
        "aider_returncode": result.returncode,
        "harness_returncode": result.returncode,
        "checks": checks_result,
        "outcome": outcome,
        "passed": outcome == "passed",
        "timed_out": timed_out,
        "empty_files": empty,
        "stray_files": stray,
        "stripped_files": stripped,
        "llm_errors": llm_errors_list,
        "run_dir": run_dir,
    }

    meta_path = os.path.join(run_dir, "meta.json")
    with open(meta_path, "w") as f:
        json.dump(meta, f, indent=2)

    return meta
