"""Local single-user server. Run with python run.py."""

import argparse
import getpass
import json
import os
import re
import sys
import threading
import warnings
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

import openai
from pydantic import ValidationError

from adapter import Submission, exchange
from contracts import Teacher
from media import Media

ROOT = Path(__file__).resolve().parent
STATIC = {
    "index.html": "text/html",
    "style.css": "text/css",
    "app.js": "text/javascript",
    "examples.json": "application/json",
}
LIMIT = 16 * 1024 * 1024


def archive_text():
    conversations = json.loads((ROOT / "web" / "examples.json").read_bytes())
    lines = ["Sujho · Edited conversations · File descriptions only"]
    for chat in conversations:
        grade = f" · Grade {chat['grade']}" if chat.get("grade") else ""
        title = f"{chat['ref']} · {chat['title']} · {chat['subject']}{grade} · {chat['date']}"
        lines.extend(["", title, ""])
        for turn in chat["turns"]:
            for side, speaker in [("sent", "Teacher"), ("received", "Sujho")]:
                for item in turn[side]:
                    if item.get("archived"):
                        body = f"[File] {item['title']}"
                    elif "event" in item:
                        body = f"[{item['event']}] {item['text']}"
                    else:
                        body = item["text"]
                    lines.append(f"{speaker}  {body}")
            lines.append("")
    return "\n".join(lines).encode("utf-8")


def api_error(exc):
    match exc:
        case openai.AuthenticationError():
            return "OpenAI rejected the key. Check your API key and restart the server."
        case openai.PermissionDeniedError() | openai.NotFoundError():
            return "Check your OpenAI project access to the requested model or resource."
        case openai.RateLimitError():
            return "OpenAI reported a rate or quota limit. Check your project limits and billing."
        case openai.APIConnectionError():
            return "Could not reach OpenAI. Check your connection and try again."
        case _:
            return f"OpenAI request failed ({type(exc).__name__})."


class Workspace:
    def __init__(self, root, client):
        self.root = root
        root.mkdir(exist_ok=True, parents=True)
        self.client = client
        self.lock = threading.Lock()

    def folder(self, tid):
        if not re.fullmatch("[a-f0-9]{32}", tid):
            raise ValueError("Invalid chat")
        return self.root / tid

    def index(self):
        files = sorted(
            self.root.glob("*/thread.json"), key=lambda p: p.stat().st_mtime, reverse=True
        )
        chats = []
        for file in files:
            state = json.loads(file.read_bytes())
            chats.append({"id": file.parent.name, "title": state["title"]})
        return {"live": bool(self.client), "chats": chats}

    def load(self, tid):
        return json.loads((self.folder(tid) / "thread.json").read_bytes())

    def post(self, data):
        if not self.lock.acquire(False):
            raise ValueError("Wait for the current reply to finish.")
        try:
            tid = data.get("id")
            if tid:
                state = self.load(tid)
                submission = Submission.model_validate(data["message"])
                if not self.client and submission.route != "reset":
                    raise ValueError("Restart the server and enter an API key for live chat.")
                exchange(state, submission, Media(self.folder(tid) / "media"), self.client)
                if len(state["turns"]) == 1 and submission.text:
                    state["title"] = submission.text[:56]
            else:
                tid = uuid4().hex
                self.folder(tid).mkdir()
                teacher = Teacher.model_validate(data.get("teacher", {}))
                state = {
                    "id": tid,
                    "title": "New conversation",
                    "teacher": teacher.model_dump(),
                    "turns": [],
                }
            dest = self.folder(tid) / "thread.json"
            temp = dest.with_suffix(".tmp")
            temp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf8")
            temp.replace(dest)
            return state
        finally:
            self.lock.release()


class Handler(BaseHTTPRequestHandler):
    def allowed(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return (
            self.headers.get("Host") == host
            and self.headers.get("Origin", f"http://{host}") == f"http://{host}"
        )

    def send(self, data, mime="application/json", status=200):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self.allowed():
            return self.send_error(403)
        app = self.server.app
        path = "index.html" if self.path == "/" else self.path[1:]
        if path == "favicon.ico":
            return self.send(b"", status=204)
        if path == "archive.txt":
            return self.send(archive_text(), "text/plain; charset=utf-8")
        if path in STATIC:
            return self.send((ROOT / "web" / path).read_bytes(), STATIC[path] + "; charset=utf-8")
        if path == "api":
            return self.send(app.index())
        if match := re.fullmatch(r"api/([0-9a-f]{32})(?:/([0-9a-f]{32}\.(pdf|png|jpg)))?", path):
            tid, name, ext = match.groups()
            try:
                if not name:
                    return self.send(app.load(tid))
                file = app.folder(tid) / "media" / name
                return self.send(
                    file.read_bytes(),
                    {"pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg"}[ext],
                )
            except FileNotFoundError:
                pass
        self.send_error(404)

    def do_POST(self):
        if (
            not self.allowed()
            or self.path != "/api"
            or self.headers.get_content_type() != "application/json"
            or self.headers.get("X-Sujho") != "local"
        ):
            return self.send_error(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= LIMIT:
                raise ValueError("Use up to 10 MB of attachments.")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                return self.send({"error": "Expected a JSON object"}, status=400)
            result = self.server.app.post(data)
        except ValidationError as exc:
            return self.send({"error": exc.errors()[0]["msg"]}, status=400)
        except (KeyError, ValueError, FileNotFoundError) as exc:
            return self.send({"error": str(exc)[:300]}, status=400)
        except openai.OpenAIError as exc:
            message = api_error(exc)
            if getattr(exc, "request_id", None):
                message += f" Request {exc.request_id}"
            return self.send({"error": message}, status=502)
        except Exception as exc:  # noqa: BLE001 - never send internal exceptions to the phone
            self.log_error("Turn failed: %s", type(exc).__name__)
            return self.send(
                {"error": f"Turn failed ({type(exc).__name__}). Check the local server."},
                status=500,
            )
        self.send(result)


def read_key():
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if key or not sys.stdin.isatty():
        return key
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass("OpenAI API key (hidden, Enter for offline mode) > ").strip()
        except (getpass.GetPassWarning, EOFError):
            print("Hidden input unavailable. Set OPENAI_API_KEY to enable live chat.")
            return ""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument(
        "--offline", action="store_true", help="Ignore any API key and skip the prompt."
    )
    args = parser.parse_args()
    key = "" if args.offline else read_key()
    client = openai.OpenAI(api_key=key, max_retries=0, timeout=180) if key else None
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.app = Workspace(ROOT / "runs" / "inbox", client)
        print(f"Open http://127.0.0.1:{server.server_port}", flush=True)
        if client:
            print("Live chat enabled. OpenAI charges may apply.", flush=True)
        else:
            print("Offline. Restart with an API key for live chat.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
