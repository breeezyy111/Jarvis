"""Browser interface for Jarvis: a local web server plus a single-page UI.

Voice works through Chrome's built-in speech recognition and speech
synthesis, which is the most reliable way to get a microphone on a
Chromebook (the Linux container often can't see the mic).
"""

from __future__ import annotations

import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import config, skills
from .brain import Brain

STATIC = Path(__file__).parent / "web"


class JarvisServer:
    def __init__(self):
        self.cfg = config.load_config()
        self.brain = Brain(self.cfg)
        self.lock = threading.Lock()
        self.events: list[str] = []
        skills.scheduler.set_notifier(self._notify)
        skills.scheduler.start()

    def _notify(self, msg: str) -> None:
        with self.lock:
            self.events.append(msg)
        print(f"⏰ {msg}")

    def status(self) -> dict:
        return {
            "mode": self.brain.mode,
            "error": self.brain.gemini_error,
            "user_name": self.cfg.get("user_name", ""),
            "honorific": self.cfg.get("honorific", "sir"),
            "city": self.cfg.get("city", ""),
            "has_key": bool(self.cfg.get("gemini_api_key")),
        }

    def chat(self, message: str) -> str:
        with self.lock:
            return self.brain.ask(message)

    def update_settings(self, data: dict) -> dict:
        for key in ("user_name", "honorific", "city"):
            if key in data:
                self.cfg[key] = str(data[key]).strip()[:100]
        if data.get("gemini_api_key"):
            self.cfg["gemini_api_key"] = str(data["gemini_api_key"]).strip()
        config.save_config(self.cfg)
        with self.lock:
            self.brain = Brain(self.cfg)
        return self.status()

    def pop_events(self) -> list[str]:
        with self.lock:
            out, self.events = self.events, []
        return out


def make_handler(app: JarvisServer):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep the terminal quiet
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data, code: int = 200) -> None:
            self._send(code, json.dumps(data).encode(), "application/json")

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/status":
                self._json(app.status())
            elif self.path == "/api/events":
                self._json({"events": app.pop_events()})
            elif self.path == "/api/lists":
                self._json({"todos": skills.list_todos(), "notes": skills.list_notes(),
                            "reminders": skills.list_reminders()})
            else:
                self._send(404, b"Not found", "text/plain")

        def do_POST(self):
            # Only accept same-origin JSON requests: stops other websites from driving Jarvis.
            if "application/json" not in self.headers.get("Content-Type", ""):
                return self._json({"error": "JSON required"}, 415)
            try:
                length = min(int(self.headers.get("Content-Length", 0)), 100_000)
                data = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, json.JSONDecodeError):
                return self._json({"error": "bad request"}, 400)
            if self.path == "/api/chat":
                msg = str(data.get("message", "")).strip()[:4000]
                if not msg:
                    return self._json({"error": "empty message"}, 400)
                self._json({"reply": app.chat(msg)})
            elif self.path == "/api/reset":
                app.brain.reset()
                self._json({"ok": True})
            elif self.path == "/api/settings":
                self._json(app.update_settings(data))
            else:
                self._json({"error": "not found"}, 404)

    return Handler


def main(port: int = 8765, open_browser: bool = True) -> None:
    app = JarvisServer()
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    url = f"http://localhost:{port}"
    print(f"J.A.R.V.I.S. web interface running at {url}")
    print(f"Brain: {app.brain.mode}" + (f"  (Gemini error: {app.brain.gemini_error})" if app.brain.gemini_error else ""))
    print("Open that address in Chrome. Press Ctrl+C here to shut down.")
    if open_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nPowering down.")
    finally:
        skills.scheduler.stop()
        server.server_close()
