#!/usr/bin/env python3
"""A tiny local REST API that serves the synthetic student scores in data/student_scores.json.

There is no standard public "student test scores" API, so this repo ships its own mock.
It uses only the standard library (http.server), so nothing extra needs installing.

    python mock_scores_api.py --port 8765
    curl http://127.0.0.1:8765/api/scores
"""
from __future__ import annotations

import argparse
import json
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DATA_FILE = Path(__file__).with_name("data") / "student_scores.json"


def make_handler(data_file: Path):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: dict) -> None:
            raw = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802 (http.server naming)
            path = self.path.split("?", 1)[0].rstrip("/")
            if path == "/health":
                self._send(HTTPStatus.OK, {"status": "ok"})
            elif path == "/api/scores":
                self._send(HTTPStatus.OK, json.loads(data_file.read_text()))
            else:
                self._send(HTTPStatus.NOT_FOUND, {"error": f"no route {path}"})

        def log_message(self, *args) -> None:  # keep test/CLI output quiet
            pass

    return Handler


def start_background(port: int = 0, data_file: Path = DATA_FILE) -> tuple[ThreadingHTTPServer, str]:
    """Start the mock API on a daemon thread. Port 0 picks a free port. Returns (server, base_url)."""
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(data_file))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Serve synthetic student scores as JSON.")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(DATA_FILE))
    print(f"Mock scores API on http://127.0.0.1:{args.port}/api/scores  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()
