import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from .process import execute


def environment(home):
    env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL", "TMPDIR", "LLMDEV_RESOURCE_LOCK", "LLMDEV_RESOURCE_TOKEN") if k in os.environ}
    env.update(HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
               XDG_DATA_HOME=str(home / ".local/share"), XDG_CACHE_HOME=str(home / ".cache"),
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               GIT_TERMINAL_PROMPT="0", BROWSER="true", NO_COLOR="1", PYTHONDONTWRITEBYTECODE="1")
    return env


def command(profile, prompt, folder):
    m = profile["model_spec"]
    name, url = m["model"], profile["base_url"]
    harness = profile["harness"]
    extra = {}
    if harness == "opencode":
        config = {"provider": {"local": {"npm": "@ai-sdk/openai-compatible",
                  "options": {"baseURL": url, "apiKey": "local", "timeout": profile["timeout_s"] * 1000},
                  "models": {name: {"name": m["name"], "limit": {
                      "context": m["ctx"], "output": min(profile["max_output_tokens"], m["ctx"])}}}}},
                  "autoupdate": False, "share": "disabled"}
        extra["OPENCODE_CONFIG_CONTENT"] = json.dumps(config)
        cmd = ["opencode", "run", "--standalone", "--model", f"local/{name}", "--format", "json", "--auto", prompt]
    elif harness == "qwen":
        cmd = ["qwen", "--auth-type", "openai", "--openai-base-url", url,
               "--openai-api-key", "local", "--model", name, "--approval-mode", "yolo", "--output-format", "json",
               "--max-session-turns", "30", "--max-tool-calls", "100",
               "--max-wall-time", str(profile["timeout_s"]), prompt]
        extra.update(QWEN_CODE_MAX_OUTPUT_TOKENS=str(min(profile["max_output_tokens"], m["ctx"])),
                     QWEN_CODE_API_TIMEOUT_MS=str(profile["timeout_s"] * 1000))
    elif harness == "aider":
        settings = folder / "aider-settings.yml"
        settings.write_text(f"- name: openai/{name}\n  use_temperature: false\n")
        cmd = ["aider", "--model", f"openai/{name}", "--yes-always", "--no-auto-commits",
               "--no-gitignore", "--no-check-update", "--analytics-disable", "--no-detect-urls",
               "--map-tokens", "2048", "--model-settings-file", str(settings),
               "--chat-history-file", str(folder / "aider.md"),
               "--input-history-file", str(folder / "aider-input.txt"), "--message", prompt]
        extra.update(OPENAI_API_BASE=url, OPENAI_API_KEY="local")
    else:
        cmd = [s.replace("{workspace}", str(folder / "workspace")).replace(
            "{request}", str(folder / "request.json")) for s in profile.get("command", [])]
        if not cmd:
            raise ValueError("Explicit command profile needs command")
    return cmd, extra


def run(profile, prompt, folder, cancel):
    cmd, extra = command(profile, prompt, folder)
    home = folder / "worker-home"
    home.mkdir(exist_ok=True)
    env = environment(home)
    env.update(extra, PWD=str(folder / "workspace"))
    code = execute(cmd, str(folder / "workspace"), env, folder / "worker.log",
                   profile["timeout_s"], cancel, profile["max_log_bytes"])
    usage = {"availability": "unavailable", "input_tokens": None, "output_tokens": None,
             "cache_read_tokens": None, "source": None}
    if profile["harness"] == "aider" and (folder / "aider.md").exists():
        pairs = re.findall(r"> Tokens:\s+([\d.]+[kK]?) sent,\s+([\d.]+[kK]?) received",
                           (folder / "aider.md").read_text(errors="replace"))
        def number(s):
            return int(float(s[:-1]) * 1000) if s[-1:].lower() == "k" else int(float(s))
        if pairs:
            usage.update(availability="estimated", input_tokens=sum(number(a) for a,b in pairs),
                         output_tokens=sum(number(b) for a,b in pairs), source="aider rounded transcript")
    if profile["harness"] in ("opencode", "qwen"):
        usage = structured_usage((folder / "worker.log").read_text(errors="replace"), profile["harness"])
    return code, usage


def installed():
    return {name: shutil.which(name) for name in ("opencode", "qwen", "aider",
              "splash", "mlx_lm.server", "llama-server", "ollama", "git")}


def structured_usage(text, harness):
    records = []
    seen = set()
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        part = event.get("part") or {}
        if harness == "opencode" and part.get("type") == "step-finish":
            tokens = part.get("tokens")
            key = part.get("id")
        elif harness == "qwen" and event.get("type") == "result":
            tokens = event.get("usage")
            key = event.get("session_id") or event.get("sessionId")
        else:
            continue
        if not isinstance(tokens, dict) or not any(k in tokens for k in ("input", "input_tokens", "prompt_tokens")):
            continue
        key = key or json.dumps(tokens, sort_keys=True)
        if key in seen:
            continue
        seen.add(key)
        records.append(tokens)
    if not records:
        return {"availability": "unavailable", "input_tokens": None, "output_tokens": None,
                "cache_read_tokens": None, "source": harness + " JSON log: no supported usage record"}
    return {"availability": "partial", "input_tokens": None, "output_tokens": None, "cache_read_tokens": None,
            "observed_input_tokens": sum(
                r.get("input", r.get("input_tokens", r.get("prompt_tokens", 0))) for r in records),
            "observed_output_tokens": sum(r.get("output", r.get("output_tokens", r.get("completion_tokens", 0))) for r in records),
            "observed_cache_read_tokens": sum(r.get("cache", {}).get("read", r.get("cached_input_tokens", 0)) for r in records),
            "raw": records, "source": harness + " JSON log",
            "note": "Observed step usage only; auxiliary requests may be absent. Raw counters retained; never claim complete task usage from these records alone."}


def identity(profile, folder):
    if profile["harness"] == "command":
        return {"scope": "test fixture", "tools": {}}
    runtime = {"splash":"splash", "mlx":"mlx_lm.server", "llama":"llama-server", "ollama":"ollama"}.get(profile["model_spec"]["backend"])
    tools = {}
    home = folder / "worker-home"
    env = environment(home)
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    for name in filter(None, (profile["harness"], runtime)):
        executable = shutil.which(name)
        data = {"path": executable, "version": None}
        if executable:
            stat = Path(executable).stat()
            data.update(size=stat.st_size, modified_ns=stat.st_mtime_ns)
            log = folder / ("version-" + name.replace(".", "-") + ".log")
            try:
                code = execute([executable, "--version"], str(folder), env, log, 3, max_log_bytes=16384)
                if code == 0:
                    data["version"] = log.read_text(errors="replace").strip()[:500]
            except Exception:
                pass
        tools[name] = data
    return {"scope": "observed installed executables; unsupported version flags remain null", "tools": tools}
