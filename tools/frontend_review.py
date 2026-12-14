"""Loopback-only synthetic frontend review; never loads HA or configuration."""

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from custom_components.vestahome.domain.board_settings import BoardSettingsError  # noqa: E402
from custom_components.vestahome.domain.library import LibraryError  # noqa: E402
from custom_components.vestahome.domain.library_names import LibraryNameError  # noqa: E402
from custom_components.vestahome.domain.presentation import review_metadata  # noqa: E402
from custom_components.vestahome.library_database import LibraryStorageError  # noqa: E402
from custom_components.vestahome.library_receipts import REQUEST_BYTES  # noqa: E402
from custom_components.vestahome.library_wire import parse  # noqa: E402
from custom_components.vestahome.source_preview import SourcePreviewError  # noqa: E402
from tools.build_private_preview import MODULES, review_module_path  # noqa: E402
from tools.review_library import ReviewLibrary  # noqa: E402

ASSETS = ROOT / "custom_components/vestahome/frontend"


class ReviewHandler(BaseHTTPRequestHandler):
    def allowed_origin(self):
        expected = f"127.0.0.1:{self.server.server_address[1]}"
        return (
            len(self.headers.get_all("Host", [])) == 1
            and len(self.headers.get_all("Origin", [])) <= 1
            and self.headers.get("Host") == expected
            and self.headers.get("Origin") in (None, "http://" + expected)
        )

    def do_GET(self):
        if not self.allowed_origin():
            self.send_error(403)
            return
        if self.path == "/":
            text = (ROOT / "tests/frontend/workspace-review.html").read_text(encoding="utf-8")
            data = (
                text.replace(
                    "__TYPING_METADATA__", json.dumps(review_metadata()).replace("<", "\\u003c")
                )
                .replace("__PREVIEW_VERSION__", "local working-tree review")
                .replace("__REVIEW_LIBRARY_TOKEN__", self.server.review_library.token)
                .encode()
            )
            content_type = "text/html; charset=utf-8"
        elif self.path == "/icon.png":
            data = (ASSETS / "icon.png").read_bytes()
            content_type = "image/png"
        elif self.path in {"/" + name for name in MODULES}:
            data = (ROOT / review_module_path(self.path[1:])).read_bytes()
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

    def do_POST(self):
        if (
            self.path != "/__review/library"
            or not self.allowed_origin()
            or len(self.headers.get_all("X-VestaHome-Review", [])) != 1
            or not self.server.review_library.authorizes(self.headers.get("X-VestaHome-Review"))
            or self.headers.get_content_type() != "application/json"
            or self.headers.get("Transfer-Encoding") is not None
        ):
            self.send_error(403)
            return
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit():
            self.send_error(400)
            return
        if len(lengths[0]) > 6:
            self.send_error(413)
            return
        length = int(lengths[0])
        if not 1 <= length <= REQUEST_BYTES + 4096:
            self.send_error(413)
            return
        self.connection.settimeout(5)
        try:
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise LibraryError("invalid_library_request")
            reply = self.server.review_library.request(parse(raw.decode("utf-8")))
            status = 200
        except (
            LibraryError,
            LibraryStorageError,
            LibraryNameError,
            BoardSettingsError,
            SourcePreviewError,
        ) as error:
            reply = {"error": str(error)}
            status = 400
        except OSError, UnicodeError, ValueError:
            reply = {"error": "invalid_library_request"}
            status = 400
        except Exception:
            # Explicit HTTP boundary: never expose a path, SQL or private payload.
            reply = {"error": "library_unavailable"}
            status = 500
        data = json.dumps(reply, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, _format, *args):
        """No request/message logging, even in local review."""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--physical-board", action="store_true")
    parser.add_argument("--connected-computers", action="store_true")
    parser.add_argument(
        "--shared-targets", "--owned-library", dest="shared_targets", action="store_true"
    )
    parser.add_argument("--uninitialized-schedules", action="store_true")
    options = parser.parse_args()
    if options.uninitialized_schedules and not options.shared_targets:
        parser.error("Uninitialized schedule review requires --shared-targets.")
    if not 1024 <= options.port <= 65535:
        parser.error("Use a local port between 1024 and 65535.")
    with (
        ReviewLibrary(
            physical_board=options.physical_board,
            connected_computers=options.connected_computers,
            shared_targets=options.shared_targets,
            uninitialized_schedules=options.uninitialized_schedules,
        ) as library,
        ThreadingHTTPServer(("127.0.0.1", options.port), ReviewHandler) as server,
    ):
        server.review_library = library
        print(
            f"Product UI / disposable synthetic Library: http://127.0.0.1:{options.port}/",
            flush=True,
        )
        server.serve_forever()
