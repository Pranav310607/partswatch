"""Local dashboard and API. Only the allowlisted assets are served."""
import csv
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from planner import plan
from engine import ROOT, MAX_BYTES, analyze, score

ASSETS = {"/": ("index.html", "text/html"), "/ui.js": ("ui.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"), "/sample.csv": ("sample.csv", "text/csv")}


class Dashboard(BaseHTTPRequestHandler):
    def reply(self, obj, status=200, kind="application/json"):
        buf = obj if isinstance(obj, bytes) else json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind+"; charset=utf-8")
        self.send_header("Content-Length", str(len(buf)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(buf)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/sample":
            return self.reply(analyze((ROOT/"sample.csv").read_bytes()))
        if path in ASSETS:
            name, kind = ASSETS[path]
            return self.reply((ROOT/name).read_bytes(), kind=kind)
        return self.reply({"error": "Not found"}, 404)

    def do_POST(self):
        if self.path not in ("/api/analyze", "/api/scenario", "/api/plan"):
            return self.reply({"error": "Not found"}, 404)
        try:
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 <= size <= (8*MAX_BYTES if self.path == '/api/plan' else MAX_BYTES):
                return self.reply({"error": "Select a CSV up to 1 MiB."}, 413)
            raw = self.rfile.read(size)
            if self.path == "/api/analyze":
                result = analyze(raw)
            else:
                payload = json.loads(raw.decode("utf-8"))
                result = plan(payload) if self.path == "/api/plan" else score(payload)
            self.reply(result)
        except (csv.Error, ValueError, RecursionError) as exc:
            self.reply({"error": str(exc)}, 400)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8765"))
    with ThreadingHTTPServer(("127.0.0.1", port), Dashboard) as http:
        print(f"PartsWatch is running at http://127.0.0.1:{port}/", flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
