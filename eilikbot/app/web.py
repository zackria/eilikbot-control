"""HTTP front end: serves the page and turns requests into controller calls."""
import json
from http.server import BaseHTTPRequestHandler
from pathlib import Path

from eilikbot import catalog, joints, motion, screen

PAGE = Path(__file__).resolve().parent / "static" / "index.html"


def page_config(demo):
    return {"limits": joints.LIMITS, "home": joints.HOME, "songs": catalog.SONGS,
            "gestures": list(motion.GESTURES), "faces": screen.EMOTIONS, "demo": demo}


def make_handler(controller, demo=False):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, body, kind="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def local(self):
            # Refuse other host names, so a web page cannot reach the robot by DNS rebinding.
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            return host in ("127.0.0.1", "localhost")

        def do_GET(self):
            if not self.local():
                return self.reply(403, {"error": "forbidden"})
            if self.path == "/":
                return self.reply(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if self.path == "/api/state":
                return self.reply(200, controller.state())
            if self.path == "/api/config":
                return self.reply(200, page_config(demo))
            self.reply(404, {"error": "not found"})

        def do_POST(self):
            # A JSON content type forces a preflight on cross-site requests, which fails.
            if not self.local() or self.headers.get_content_type() != "application/json":
                return self.reply(403, {"error": "forbidden"})
            name = self.path.removeprefix("/api/")
            try:
                length = min(int(self.headers.get("Content-Length") or 0), 4096)
                body = json.loads(self.rfile.read(length) or b"{}")
                if name == "stop":
                    result = controller.stop()
                elif name == "live":
                    result = controller.live()
                elif name == "unwatch":
                    result = controller.unwatch()
                elif name == "read":
                    result = {"pose": controller.read()}
                elif name in controller.actions:
                    result = controller.start(name, body)
                else:
                    return self.reply(404, {"error": "not found"})
            except Exception as err:
                return self.reply(400, {"error": str(err) or type(err).__name__})
            self.reply(200, dict(controller.state(), **(result or {})))

    return Handler
