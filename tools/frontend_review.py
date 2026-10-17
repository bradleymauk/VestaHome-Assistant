"""Loopback-only synthetic frontend review; never loads HA or configuration."""

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.domain.presentation import review_metadata  # noqa: E402

ASSETS = ROOT / "custom_components/vestahome/frontend"


class ReviewHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            text = (ROOT / "tests_frontend/review.html").read_text(encoding="utf-8")
            data = (
                text.replace(
                    "__TYPING_METADATA__", json.dumps(review_metadata()).replace("<", "\\u003c")
                )
                .replace("__PREVIEW_VERSION__", "local working-tree review")
                .encode()
            )
            content_type = "text/html; charset=utf-8"
        elif self.path in {
            "/index.js",
            "/editor.js",
            "/session.js",
            "/styles.js",
            "/library-review.js",
            "/schedule-review.js",
        }:
            data = (ASSETS / self.path[1:]).read_bytes()
            content_type = "text/javascript; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, _format, *args):
        """No request/message logging, even in local review."""


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 8765), ReviewHandler) as server:
        print("Synthetic review only: http://127.0.0.1:8765/", flush=True)
        server.serve_forever()
