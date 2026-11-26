"""Local web interface for the Factory CLI."""
import json
import os
import re
import secrets
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from llmdev.dashboard_web import local_host

IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9-]{0,127}")
REVISION = re.compile(r"[0-9a-f]{40,64}")


class FactoryError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class Factory:
    def __init__(self, cli, run=subprocess.run):
        self.cli = str(cli)
        self.run = run

    def call(self, *args):
        process = self.run([self.cli, *args], capture_output=True, text=True, timeout=30)
        try:
            payload = json.loads(process.stdout)
        except ValueError as exc:
            raise FactoryError("The Factory CLI did not return JSON.", 503) from exc
        if process.returncode or not payload.get("ok"):
            status = {3: 409, 4: 404}.get(process.returncode, 400)
            raise FactoryError(payload.get("error", {}).get("message", "Factory operation failed."), status)
        return payload["result"]

    def overview(self):
        projects = self.call("project", "list")
        requests = [
            request for project in projects
            for request in self.call("--project", project["id"], "request", "list")
        ]
        return {"projects": [{"id": project["id"]} for project in projects],
                "requests": requests, "default_parent": str(Path.home() / "code")
                if (Path.home() / "code").is_dir() else str(Path.home())}

    def create_project(self, parent, name, idea):
        if not IDENTIFIER.fullmatch(name):
            raise FactoryError("Use lowercase letters, numbers and hyphens for the folder name.")
        parent = Path(parent).expanduser()
        if not parent.is_absolute() or not parent.is_dir():
            raise FactoryError("Choose an existing absolute parent folder.")
        root = parent.resolve() / name
        if any(project["id"] == name for project in self.call("project", "list")):
            raise FactoryError("A project with this name already exists.", 409)
        try:
            root.mkdir()
        except FileExistsError as exc:
            raise FactoryError("That folder already exists. Choose another name.", 409) from exc

        def git(*args):
            process = self.run(["git", "-C", str(root), *args], capture_output=True,
                               text=True, timeout=30)
            if process.returncode:
                raise FactoryError(process.stderr.strip() or "Git setup failed.")

        try:
            git("init", "-b", "main")
            (root / "BRIEF.md").write_text(f"# {name}\n\n{idea}\n", encoding="utf-8")
            git("add", "--", "BRIEF.md")
            git("-c", "user.name=Local LLM Dev", "-c", "user.email=llm-dev@localhost",
                "commit", "-m", "Save the initial project brief")
            project = self.call("project", "init", "--root", str(root))
            return self.call("--project", project["id"], "request", "create",
                             "--title=Build " + name, "--text=" + idea)
        except (FactoryError, OSError, subprocess.TimeoutExpired) as exc:
            raise FactoryError(f"Setup stopped in {root}. Files were kept there. {exc}", 409) from exc

    def action(self, data):
        def field(key, limit=4000):
            value = data.get(key)
            if not isinstance(value, str) or not value.strip() or len(value) > limit or "\0" in value:
                raise FactoryError(f"Invalid {key}.")
            return value.strip()

        def identifier(key):
            value = field(key, 128)
            if not IDENTIFIER.fullmatch(value):
                raise FactoryError(f"Invalid {key}.")
            return value

        action = field("action", 20)
        if action == "new-project":
            return self.create_project(field("parent", 4096), field("name", 80), field("idea"))
        project = identifier("project")
        scope = ("--project", project)
        if action == "create":
            return self.call(*scope, "request", "create", "--title=" + field("title", 160),
                             "--text=" + field("text"))
        request = identifier("id")
        if action == "brief":
            return self.call(*scope, "request", "brief", request)
        if action == "diff":
            delivery = identifier("delivery")
            state = self.call(*scope, "request", "show", request)
            item = next((item for item in state["deliveries"] if item["id"] == delivery), None)
            if item is None or not REVISION.fullmatch(item["revision"]):
                raise FactoryError("Delivery not found.", 404)
            root = next((p["root"] for p in self.call("project", "list") if p["id"] == project), None)
            if root is None:
                raise FactoryError("Project not found.", 404)
            result = self.run(["git", "-C", root, "show", "--format=", "--no-ext-diff",
                               "--no-textconv", item["revision"], "--"], capture_output=True,
                              text=True, errors="replace", timeout=10)
            if result.returncode:
                raise FactoryError("The delivered revision is unavailable.", 404)
            limit = 200_000
            return {"diff": result.stdout[:limit], "truncated": len(result.stdout) > limit}
        if action in ("approve", "answer"):
            version = data.get("version")
            if type(version) is not int or version < 1:
                raise FactoryError("Invalid request version.")
            expect = ("--expect-version", str(version))
            if action == "answer":
                return self.call(*scope, "request", "resume", request,
                                 "--answer=" + field("answer"), *expect)
            revision = field("revision", 64)
            if not REVISION.fullmatch(revision):
                raise FactoryError("Invalid delivery revision.")
            return self.call(*scope, "approve", request, identifier("delivery"),
                             "--revision", revision, *expect)
        raise FactoryError("Unknown action.")


def handler(factory, page, token, port):
    class Handler(BaseHTTPRequestHandler):
        def respond(self, status, payload):
            html = isinstance(payload, str)
            body = (payload if html else json.dumps(payload)).encode()
            self.send_response(status)
            self.send_header("Content-Type", ("text/html" if html else "application/json") + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def route(self, post=False):
            if not local_host(self.headers.get("Host", ""), port):
                return self.respond(403, {"error": "Invalid local host."})
            try:
                if not post and self.path == "/":
                    return self.respond(200, page.replace("__TOKEN__", token))
                if self.path != "/api/work":
                    raise FactoryError("Page not found.", 404)
                if not post:
                    return self.respond(200, factory.overview())
                if not secrets.compare_digest(self.headers.get("X-Token", "").encode(), token.encode()):
                    raise FactoryError("Reload this page and try again.", 403)
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 24_000 or self.headers.get_content_type() != "application/json":
                    raise FactoryError("Invalid request body.")
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise FactoryError("Invalid request body.")
                return self.respond(200, {"result": factory.action(data)})
            except FactoryError as exc:
                return self.respond(exc.status, {"error": str(exc)})
            except ValueError:
                return self.respond(400, {"error": "Invalid request body."})
            except (OSError, subprocess.TimeoutExpired):
                return self.respond(503, {"error": "The Factory CLI is unavailable."})

        def do_GET(self):
            self.route()

        def do_POST(self):
            self.route(post=True)

    return Handler


def serve(cli, port):
    page = Path(__file__).with_name("factory_work.html").read_text(encoding="utf-8")
    if not os.access(cli, os.X_OK):
        raise SystemExit(f"Factory CLI not found at {cli}. Pass --factory-cli.")
    token = secrets.token_hex(24)
    with ThreadingHTTPServer(("127.0.0.1", port), handler(Factory(cli), page, token, port)) as server:
        print(f"Factory Work: http://127.0.0.1:{port}/", flush=True)
        server.serve_forever()
