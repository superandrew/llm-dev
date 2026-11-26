"""HTTP side of the control room: a closed list of actions, jobs, notifications.

Listens on 127.0.0.1 only. Every POST needs the token kept in state/dashboard.token
(the page gets it from the server, other sites cannot read it) and a local Host header.
"""
import json
import os
import re
import secrets
import subprocess
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from llmdev import dashboard

CARD_RE = re.compile(r"^\d{3}$")
STEP_RE = re.compile(r"^(todo|working|spec|runs|committed)$")
SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")


def action_command(action, args, lab):
    """The command an action runs, or raise ValueError. The only way a button touches the Mac.
    Every step names the card and the step the page saw: bin/experiment refuses if they moved."""
    exp = os.path.join(lab, "bin", "experiment")
    card = str(args.get("card", ""))
    step = str(args.get("step", ""))
    if action in ("start", "measure", "commit"):
        if not CARD_RE.match(card) or not STEP_RE.match(step):
            raise ValueError("card or step not valid")
        allowed = {"start": ("todo",), "measure": ("committed",), "commit": ("working", "runs")}
        if step not in allowed[action]:
            raise ValueError(f"{action} is not a step from {step}")
        expect = ["--expect", f"{card}:{step}"]
        if action != "commit":
            return [exp, "next"] + expect
        sha = str(args.get("sha", "")).strip().lower()
        if not SHA_RE.match(sha):
            raise ValueError("commit not valid: 7 to 40 hex characters")
        return [exp, "approve", card, sha] + expect
    if action == "minutes":
        n = str(args.get("value", ""))
        if not CARD_RE.match(card) or not n.isdigit() or not 0 < int(n) < 600:
            raise ValueError("card or minutes not valid")
        return [exp, "set", card, f"andrew_min={n}"]
    if action == "stop_model":
        name = str(args.get("name", ""))
        if not re.match(r"^[a-z0-9.-]+$", name):
            raise ValueError("model name not valid")
        return [os.path.join(lab, "bin", "llm"), "stop", name]
    raise ValueError(f"unknown action {action}")


LONG = {"start", "measure"}  # may run the worker or a measure: run as a job


class Jobs:
    """One background job at a time, its output in state/dashboard-jobs/."""

    def __init__(self, lab, popen=subprocess.Popen):
        self.lab, self.popen, self.cur = lab, popen, None
        self.dir = os.path.join(lab, "state", "dashboard-jobs")

    def busy(self):
        return self.cur is not None and self.cur["proc"].poll() is None

    def start(self, action, cmd):
        if self.busy():
            raise ValueError("another job is running")
        os.makedirs(self.dir, exist_ok=True)
        path = os.path.join(self.dir, datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{action}.log")
        with open(path, "w") as out:  # the child keeps its own copy of the file
            proc = self.popen(cmd, cwd=self.lab, stdout=out, stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL)
        self.cur = {"action": action, "cmd": cmd, "log": path, "proc": proc,
                    "started": datetime.now().isoformat(timespec="seconds")}

    def info(self):
        if not self.cur:
            return None
        tail = ""
        if os.path.exists(self.cur["log"]):
            with open(self.cur["log"], errors="replace") as f:
                tail = f.read()[-3000:]
        code = self.cur["proc"].poll()
        return {"action": self.cur["action"], "started": self.cur["started"], "running": code is None,
                "returncode": code, "tail": tail}


def record(lab, entry):
    os.makedirs(os.path.join(lab, "state"), exist_ok=True)
    with open(os.path.join(lab, "state", "dashboard-actions.jsonl"), "a") as f:
        f.write(json.dumps(entry) + "\n")


def token(lab):
    p = os.path.join(lab, "state", "dashboard.token")
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(secrets.token_hex(16))
        os.chmod(p, 0o600)
    return open(p).read().strip()


def local_host(host, port):
    return host in (f"127.0.0.1:{port}", f"localhost:{port}")


def notify(title, text, run=subprocess.run):
    script = f'display notification {json.dumps(text)} with title {json.dumps(title)}'
    run(["osascript", "-e", script], capture_output=True)


def watch(get_todo, seen, notify_fn=notify, sleep=time.sleep, rounds=None):
    """Notify each new item of 'your turn' once. rounds=None: forever."""
    n = 0
    while rounds is None or n < rounds:
        try:
            for t in get_todo():
                key = t.get("kind", "") + t.get("card", "") + t["text"]
                if key not in seen and t.get("kind") != "plan":
                    seen.add(key)
                    notify_fn("llm-dev: tocca a te", t["text"])
        except Exception:
            pass
        n += 1
        sleep(60)


def make_handler(lab, exp, page, jobs, tok, port):
    sp = os.path.expanduser("~/code/studiopilot")

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else (
                json.dumps(body).encode() if ctype == "application/json" else body.encode())
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not local_host(self.headers.get("Host", ""), port):
                return self.send(403, {"error": "host"})
            u = urlparse(self.path)
            if u.path == "/":
                return self.send(200, page.replace("__TOKEN__", tok), "text/html")
            if u.path == "/api/state":
                s = dashboard.snapshot(lab, exp)
                s["job"] = jobs.info()
                return self.send(200, s)
            if u.path == "/api/prompt":
                card = parse_qs(u.query).get("card", [""])[0]
                st = json.load(open(exp.STATE))
                c = next((c for c in st["cards"] if c["id"] == card and c.get("base")), None)
                return self.send(200, {"prompt": exp.prompt(c) if c else ""})
            if u.path == "/api/diff":
                r = subprocess.run(["git", "-C", sp, "diff", "--stat", "--", ".", ":(exclude)AGENTS.md"],
                                   capture_output=True, text=True)
                d = subprocess.run(["git", "-C", sp, "diff", "--", ".", ":(exclude)AGENTS.md"],
                                   capture_output=True, text=True)
                return self.send(200, {"stat": r.stdout, "diff": d.stdout[:200000]})
            return self.send(404, {"error": "not found"})

        def do_POST(self):
            if not local_host(self.headers.get("Host", ""), port) or self.headers.get("X-Token") != tok:
                return self.send(403, {"error": "forbidden"})
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0") or 0)) or b"{}")
            action, args = body.get("action", ""), body.get("args", {})
            entry = {"at": datetime.now().isoformat(timespec="seconds"), "who": "andrew",
                     "action": action, "args": args}
            if action == "request":
                text = str(args.get("text", "")).strip()[:2000]
                if not text:
                    return self.send(400, {"error": "empty request"})
                d = os.path.join(lab, "state", "requests")
                os.makedirs(d, exist_ok=True)
                name = datetime.now().strftime("%Y%m%d-%H%M%S") + ".json"
                json.dump({"at": entry["at"], "text": text, "status": "new"}, open(os.path.join(d, name), "w"))
                entry["result"] = "saved"
                record(lab, entry)
                return self.send(200, {"ok": True})
            try:
                cmd = action_command(action, args, lab)
                if action in LONG:
                    jobs.start(action, cmd)
                    entry["result"] = "started"
                    out = {"ok": True, "job": True}
                else:
                    r = subprocess.run(cmd, cwd=lab, capture_output=True, text=True, timeout=120)
                    entry["result"] = f"exit {r.returncode}"
                    out = {"ok": r.returncode == 0, "output": (r.stdout + r.stderr)[-2000:]}
                    if r.returncode:
                        out["error"] = (r.stderr or r.stdout).strip()[-300:] or f"exit {r.returncode}"
            except ValueError as e:
                entry["result"] = f"refused: {e}"
                out = {"ok": False, "error": str(e)}
            record(lab, entry)
            return self.send(200, out)

    return H


def serve(lab, exp, page, port=8765, notify_on=True):
    tok = token(lab)
    jobs = Jobs(lab)
    if notify_on:
        threading.Thread(target=watch, args=(lambda: dashboard.snapshot(lab, exp)["todo"], set()),
                         daemon=True).start()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(lab, exp, page, jobs, tok, port))
    print(f"control room on http://127.0.0.1:{port}  (Ctrl-C to stop)", flush=True)
    httpd.serve_forever()
