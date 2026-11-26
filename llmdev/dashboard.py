"""Data of the control room (bin/dashboard): one snapshot of goals, flows, the Mac and numbers.

Everything is read from the files the scripts and the Claude sessions already write;
nothing here changes state. Outside-world calls are parameters with the real one as default.
"""
import json
import os
import re
import shutil
import subprocess
import time
import tomllib
from datetime import datetime, timedelta

from llmdev import registry, server, system

ANDREW, CLAUDE, MAC = "andrew", "claude", "mac"
IDLE_S = 300  # a Claude session silent this long is probably waiting for Andrew


def parse_thermal(text):
    """Thermal pressure level from notifyutil (0 nominal ... 4), or None."""
    m = re.search(r"(\d+)\s*$", text or "")
    return int(m.group(1)) if m else None


def parse_power(text):
    """{"source": "ac" | "battery" | "?", "percent": int | None} from `pmset -g batt`."""
    src = "ac" if "AC Power" in (text or "") else "battery" if "Battery Power" in (text or "") else "?"
    m = re.search(r"(\d+)%", text or "")
    return {"source": src, "percent": int(m.group(1)) if m else None}


def parse_jobs(text):
    """Long work running on the Mac, from `ps -axo pid=,etime=,command=`."""
    jobs = []
    for line in (text or "").splitlines():
        parts = line.split(None, 2)
        if len(parts) < 3:
            continue
        pid, elapsed, cmd = parts
        for key, label in (("bin/study", "study"), ("bin/batch", "batch"),
                           ("bin/experiment next", "experiment step"), ("aider ", "aider")):
            if key in cmd and "grep" not in cmd:
                jobs.append({"pid": int(pid), "elapsed": elapsed, "what": label, "command": cmd[:160]})
                break
    return jobs


def _out(run, cmd):
    try:
        p = run(cmd, capture_output=True, text=True, timeout=5)
        return p.stdout if p.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def served_models(root, state_dir, status=server.status):
    """Models with a pid file, and whether they answer."""
    path = os.path.join(root, "models.toml")
    models = registry.load(path) if os.path.exists(path) else {}
    out = []
    for f in sorted(os.listdir(state_dir)) if os.path.isdir(state_dir) else []:
        name = f[:-4] if f.endswith(".pid") else None
        if name in models:
            s = status(models[name], state_dir)
            if s.get("pid"):
                out.append({"name": name, "healthy": s.get("healthy"), "pid": s.get("pid")})
    return out


def machine(root, run=subprocess.run, disk=shutil.disk_usage, sample=system.sample,
            models=served_models):
    thermal = parse_thermal(_out(run, ["notifyutil", "-g", "com.apple.system.thermalpressurelevel"]))
    power = parse_power(_out(run, ["pmset", "-g", "batt"]))
    free = disk(os.path.expanduser("~")).free
    s = sample(run)
    m = {"thermal": thermal, "power": power, "disk_free_gb": round(free / 1e9),
         "gpu_percent": s.get("gpu_percent"),
         "gpu_memory_gb": round(s["gpu_memory_bytes"] / 1e9, 1) if "gpu_memory_bytes" in s else None,
         "swap_used_gb": round(s["swap_used_bytes"] / 1e9, 1) if "swap_used_bytes" in s else None,
         "models": models(root, os.path.join(root, "state")),
         "jobs": parse_jobs(_out(run, ["ps", "-axo", "pid=,etime=,command="]))}
    warn = []
    if power["source"] == "battery":
        warn.append(f"Il Mac va a batteria ({power['percent']}%): un run lungo lo scarica in un'ora")
    if thermal is not None and thermal >= 2 and not m["jobs"]:
        warn.append("Termica alta senza run in corso")
    if m["disk_free_gb"] < 50:
        warn.append(f"Disco quasi pieno: {m['disk_free_gb']} GB liberi")
    if m["swap_used_gb"] and m["swap_used_gb"] > 4:
        warn.append(f"Swap a {m['swap_used_gb']} GB: troppi modelli in memoria?")
    m["warnings"] = warn
    return m


def load_plan(path):
    if not os.path.exists(path):
        return {"goals": [], "andrew": []}
    data = tomllib.loads(open(path).read())
    return {"goals": data.get("goal", []), "andrew": data.get("andrew", [])}


# ---- the delegation experiment as a flow ----

D_STEPS = [("Avvio", ANDREW), ("Patch di Claude", CLAUDE), ("Revisione e commit", ANDREW),
           ("Misura", MAC)]
S_STEPS = [("Avvio", ANDREW), ("Spec di Claude", CLAUDE), ("qwen38 x2", MAC),
           ("Correzione di Claude", CLAUDE), ("Revisione e commit", ANDREW), ("Misura", MAC)]


def card_position(card, session_age_s, spec_exists):
    """Index of the current step of a card and its state: waiting, running or done."""
    arm, step = card["arm"], card["step"]
    steps = D_STEPS if arm == "D" else S_STEPS
    if step == "todo":
        return 0, "waiting"
    if step == "measured":
        return len(steps), "done"
    if step == "committed":
        return len(steps) - 1, "waiting"
    if step == "spec":
        return 2, "running"
    if step == "runs":
        idle = session_age_s is None or session_age_s > IDLE_S
        return (4, "waiting") if idle else (3, "running")
    # working
    if session_age_s is None:
        return 1, "waiting"  # nobody opened the Claude session yet
    if session_age_s > IDLE_S:
        # D: Claude is done, Andrew reviews. S without spec yet: Claude stopped, maybe a question.
        return (2, "waiting") if arm == "D" else (1, "waiting")
    return 1, "running"


def experiment_flow(state, session_age=lambda card: None, spec_exists=lambda card: False):
    """The experiment as a flow: cards with steps, and what each actor should do now."""
    cards, todo = [], []
    active = next((c for c in state["cards"] if c["step"] != "measured"), None)
    for c in state["cards"]:
        steps = D_STEPS if c["arm"] == "D" else S_STEPS
        if c is active:
            age = session_age(c)
            idx, st = card_position(c, age, spec_exists(c))
        elif c["step"] == "measured":
            idx, st, age = len(steps), "done", None
        else:
            idx, st, age = -1, "later", None
        cells = []
        for i, (label, actor) in enumerate(steps):
            s = "done" if i < idx else st if i == idx else "todo"
            cells.append({"label": label, "actor": actor, "state": s})
        cards.append({"id": c["id"], "arm": c["arm"], "pair": c["pair"], "topic": c.get("topic", ""),
                      "step": c["step"], "steps": cells, "measures": c.get("measures"),
                      "andrew_min": c.get("andrew_min"), "session_age_s": age})
        if c["step"] == "measured" and not c.get("andrew_min"):
            todo.append({"kind": "minutes", "card": c["id"],
                         "text": f"Quanti minuti hai speso a rivedere la card {c['id']}?",
                         "why": "serve alla misura del costo per patch approvata"})
    if active:
        a = next(x for x in cards if x["id"] == active["id"])
        cur = next((s for s in a["steps"] if s["state"] in ("waiting", "running")), None)
        name = f"card {a['id']} ({'modifica diretta' if a['arm'] == 'D' else 'spec breve'})"
        if cur and cur["state"] == "waiting" and cur["actor"] == ANDREW:
            if cur["label"] == "Avvio":
                todo.insert(0, {"kind": "start", "card": a["id"], "step": a["step"],
                                "text": f"Avvia la {name}",
                                "why": "registra il punto di partenza e prepara il prompt per Claude"})
            else:
                todo.insert(0, {"kind": "commit", "card": a["id"], "step": a["step"],
                                "text": f"Rivedi il diff della {name}, committalo in studiopilot "
                                        f"con \"(card {a['id']})\" nel messaggio e approva il commit",
                                "why": "Claude sembra aver finito (sessione ferma da qualche minuto)"})
        elif cur and cur["state"] == "waiting" and cur["actor"] == CLAUDE and a["session_age_s"] is None:
            todo.insert(0, {"kind": "session", "card": a["id"],
                            "text": f"Apri una sessione Claude in studiopilot per la {name}",
                            "why": "incolla il prompt: Claude fa il lavoro e ti mostra il diff"})
        elif cur and cur["state"] == "waiting" and cur["actor"] == CLAUDE:
            todo.insert(0, {"kind": "look", "card": a["id"],
                            "text": f"La sessione Claude della {name} è ferma: guarda se ti ha chiesto qualcosa",
                            "why": "non scrive da più di 5 minuti e la spec non c'è ancora"})
        elif cur and cur["state"] == "waiting" and cur["actor"] == MAC:
            todo.insert(0, {"kind": "measure", "card": a["id"], "step": a["step"],
                            "text": f"Misura la {name}",
                            "why": "hai committato: il Mac calcola token, minuti e righe corrette"})
    done = sum(1 for c in state["cards"] if c["step"] == "measured")
    return {"id": "experiment", "title": "Esperimento: conviene delegare?", "goal": "cost",
            "progress": f"{done} di {len(state['cards'])} card misurate", "cards": cards, "todo": todo}


# ---- numbers ----

def run_records(runs_dir):
    """meta.json of every card run, with start time, model, passed, seconds."""
    out = []
    for d in os.listdir(runs_dir) if os.path.isdir(runs_dir) else []:
        p = os.path.join(runs_dir, d, "meta.json")
        if not d[:8].isdigit() or not os.path.exists(p):
            continue
        try:
            m = json.load(open(p))
            start, end = datetime.fromisoformat(m["started"]), datetime.fromisoformat(m["ended"])
        except (ValueError, KeyError):
            continue
        out.append({"card": m.get("card_id"), "model": m.get("model_name"), "passed": bool(m.get("passed")),
                    "started": start, "seconds": (end - start).total_seconds(),
                    "timed_out": m.get("timed_out"), "llm_errors": m.get("llm_errors") or []})
    return out


def window(records, start, end):
    rs = [r for r in records if start <= r["started"] < end]
    red = [r for r in rs if not r["passed"]]
    return {"runs": len(rs), "green": len(rs) - len(red), "red": len(red),
            "mac_min": round(sum(r["seconds"] for r in rs) / 60),
            "red_min": round(sum(r["seconds"] for r in red) / 60)}


def numbers(records, exp_state, commits_7d, now):
    week = window(records, now - timedelta(days=7), now)
    before = window(records, now - timedelta(days=14), now - timedelta(days=7))
    measured = [c for c in (exp_state or {}).get("cards", []) if c.get("measures")]
    per_arm = {}
    for arm in ("D", "S"):
        cs = [c["measures"] for c in measured if c["arm"] == arm and "cloud_eq" in c["measures"]]
        if cs:
            per_arm[arm] = {"cards": len(cs), "cloud_eq": round(sum(m["cloud_eq"] for m in cs) / len(cs)),
                            "supervisor_min": round(sum(m.get("supervisor_min", 0) for m in cs) / len(cs))}
    return {"week": week, "before": before, "commits_7d": commits_7d, "per_arm": per_arm}


# ---- the whole snapshot ----

def snapshot(root, exp=None, run=subprocess.run, now=datetime.now, mach=machine):
    """Everything the page shows. exp: the bin/experiment module (None if not set up)."""
    plan = load_plan(os.path.join(root, "docs", "PLAN.toml"))
    flows, todo, exp_state = [], [], None
    if exp is not None and os.path.exists(exp.STATE):
        exp_state = json.load(open(exp.STATE))

        def session_age(card):
            t = exp.transcript(card) if card.get("started") else None
            return time.time() - os.path.getmtime(t) if t else None

        f = experiment_flow(exp_state, session_age, lambda c: bool(exp.spec_file(c)))
        for t in f["todo"]:
            if t["kind"] == "commit":
                t["head"] = exp.head()[:12]
        flows.append(f)
        todo += f["todo"]
    for t in plan["andrew"]:
        if t.get("status") in ("todo", "check"):
            todo.append({"kind": "plan", "text": t["task"], "goal": t.get("goal"),
                         "why": "da confermare: scritto nel piano il 10 novembre" if t["status"] == "check" else ""})
    sp = os.path.expanduser("~/code/studiopilot")
    commits = _out(run, ["git", "-C", sp, "log", "--since=7.days", "--oneline"]).splitlines()
    log = []
    for p in (os.path.join(root, "runs", "experiment-delegation", "log.txt"),):
        if os.path.exists(p):
            log += open(p).read().splitlines()[-30:]
    acts = os.path.join(root, "state", "dashboard-actions.jsonl")
    if os.path.exists(acts):
        log += [f"{a['at']} {a['who']}: {a['action']} {a.get('args', '')} -> {a.get('result', '')}"
                for a in map(json.loads, open(acts).read().splitlines()[-30:])]
    return {"at": now().isoformat(timespec="seconds"), "todo": todo, "goals": plan["goals"],
            "flows": flows, "machine": mach(root, run),
            "numbers": numbers(run_records(os.path.join(root, "runs")), exp_state, len(commits), now()),
            "log": sorted(log, reverse=True)[:40]}
