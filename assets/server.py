#!/usr/bin/env python3
"""Claude Tour server — serves the tour UI and brokers comment batches between
the browser and the Claude Code session.

Usage:
    python3 server.py --dir <tour-dir> [--port 8790]

The tour dir must contain tour.json (written by the /code-review-tour skill).
The server creates batches/ and results/ inside it.

Endpoints:
    GET  /            tour.html (from this file's directory)
    GET  /tour.json   tour data
    GET  /pending     last mirrored pending set (crash recovery)
    GET  /results     {"results": {"<n>": [{"id","polished"}...]}, "finished": bool}
    GET  /health      {"ok": true}
    POST /pending     mirror of the browser's pending comments -> pending.json
    POST /batch       {"comments":[...]} -> batches/batch-<n>.json, returns {"batch": n}
    POST /finish      final comment state -> finish.json, then the server exits
                      (its exit wakes the Claude session for final assembly)

Stdlib only. Single file. No third-party dependencies.
"""

import argparse
import json
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ASSETS_DIR = Path(__file__).resolve().parent
BATCH_LOCK = threading.Lock()


def find_port(host: str, start: int, attempts: int = 20) -> int:
    for port in range(start, start + attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((host, port))
                return port
            except OSError:
                continue
    raise SystemExit(f"no free port in {start}..{start + attempts - 1}")


class TourHandler(BaseHTTPRequestHandler):
    tour_dir: Path = None  # set in main()
    server_ref = None      # set in main()

    # -- helpers ---------------------------------------------------------
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj).encode(), "application/json")

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0 or length > 10_000_000:
            return None
        try:
            return json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None

    def log_message(self, fmt, *args):  # quiet: only meaningful events print
        pass

    # -- GET --------------------------------------------------------------
    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            page = ASSETS_DIR / "tour.html"
            if not page.exists():
                self._send(500, b"tour.html missing next to server.py", "text/plain")
                return
            self._send(200, page.read_bytes(), "text/html; charset=utf-8")
        elif path == "/tour.json":
            data = self.tour_dir / "tour.json"
            if not data.exists():
                self._json({"error": "tour.json not found"}, 404)
                return
            self._send(200, data.read_bytes(), "application/json")
        elif path == "/pending":
            pending = self.tour_dir / "pending.json"
            body = pending.read_bytes() if pending.exists() else b"[]"
            self._send(200, body, "application/json")
        elif path == "/results":
            results = {}
            results_dir = self.tour_dir / "results"
            if results_dir.is_dir():
                for f in sorted(results_dir.glob("batch-*.json")):
                    num = f.stem.replace("batch-", "")
                    try:
                        results[num] = json.loads(f.read_text())
                    except json.JSONDecodeError:
                        continue
            finished = (self.tour_dir / "finish.json").exists()
            self._json({"results": results, "finished": finished})
        elif path == "/health":
            self._json({"ok": True})
        elif path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
        else:
            self._json({"error": "not found"}, 404)

    # -- POST -------------------------------------------------------------
    def do_POST(self):
        path = self.path.split("?")[0]
        body = self._read_body()
        if body is None:
            self._json({"error": "bad json body"}, 400)
            return

        if path == "/pending":
            tmp = self.tour_dir / "pending.json.tmp"
            tmp.write_text(json.dumps(body, indent=2))
            tmp.replace(self.tour_dir / "pending.json")
            self._json({"ok": True})

        elif path == "/batch":
            comments = body.get("comments") if isinstance(body, dict) else None
            if not comments:
                self._json({"error": "no comments in batch"}, 400)
                return
            batches_dir = self.tour_dir / "batches"
            batches_dir.mkdir(exist_ok=True)
            with BATCH_LOCK:
                existing = [
                    int(f.stem.replace("batch-", ""))
                    for f in batches_dir.glob("batch-*.json")
                    if f.stem.replace("batch-", "").isdigit()
                ]
                num = max(existing, default=0) + 1
                payload = {"batch": num, "comments": comments}
                tmp = batches_dir / f"batch-{num}.json.tmp"
                tmp.write_text(json.dumps(payload, indent=2))
                tmp.replace(batches_dir / f"batch-{num}.json")
            print(f"TOUR_BATCH {num} ({len(comments)} comments)", flush=True)
            self._json({"batch": num})

        elif path == "/finish":
            tmp = self.tour_dir / "finish.json.tmp"
            tmp.write_text(json.dumps(body, indent=2))
            tmp.replace(self.tour_dir / "finish.json")
            self._json({"ok": True})
            print("TOUR_FINISHED — review handed off to Claude", flush=True)
            threading.Thread(target=self.server_ref.shutdown, daemon=True).start()

        else:
            self._json({"error": "not found"}, 404)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", required=True, help="tour directory (contains tour.json)")
    parser.add_argument("--port", type=int, default=8790)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()

    tour_dir = Path(args.dir).expanduser().resolve()
    if not (tour_dir / "tour.json").exists():
        sys.exit(f"tour.json not found in {tour_dir}")
    (tour_dir / "batches").mkdir(exist_ok=True)
    (tour_dir / "results").mkdir(exist_ok=True)

    port = find_port(args.host, args.port)
    TourHandler.tour_dir = tour_dir
    server = ThreadingHTTPServer((args.host, port), TourHandler)
    TourHandler.server_ref = server

    print(f"TOUR_URL http://{args.host}:{port}", flush=True)
    print(f"TOUR_DIR {tour_dir}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    print("TOUR_SERVER_EXIT", flush=True)


if __name__ == "__main__":
    main()
