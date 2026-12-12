"""Serve Parcel Atlas at http://127.0.0.1:54690/ with the Maps key from .env."""
from html import escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse
import json
import sqlite3
import sys
from urllib.parse import urlsplit

import resale

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = 54690
ASSETS = {
    "index.html": "text/html",
    "styles.css": "text/css",
    "app.js": "text/javascript",
    "localities.js": "text/javascript",
    "overview-map.js": "text/javascript",
    "google-map.js": "text/javascript",
    "resale.js": "text/javascript",
}


def browser_key():
    try:
        lines = (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return ""
    for line in lines:
        name, separator, value = line.partition("=")
        if separator and name.strip() == "GOOGLE_MAPS_API_KEY":
            return value.strip().strip("\"'")
    return ""


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        self.serve_asset(send_body=True)

    def do_HEAD(self):
        self.serve_asset(send_body=False)

    def serve_asset(self, send_body):
        port = self.server.server_port
        if self.headers.get("Host") not in {f"{HOST}:{port}", f"localhost:{port}"}:
            self.send_error(HTTPStatus.BAD_REQUEST)
            return
        path = urlsplit(self.path).path
        if path == "/api/v1/areas/yapral/evidence":
            self.serve_resale(send_body)
            return
        name = "index.html" if path == "/" else path.removeprefix("/")
        if name not in ASSETS:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            payload = (ROOT / "web" / name).read_bytes()
            if name == "index.html":
                placeholder = '<meta name="google-maps-api-key" content="">'
                configured = f'<meta name="google-maps-api-key" content="{escape(browser_key(), quote=True)}">'
                payload = payload.decode("utf-8-sig").replace(placeholder, configured, 1).encode("utf-8")
        except OSError:
            self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        self.send_payload(HTTPStatus.OK, ASSETS[name], payload, send_body)

    def serve_resale(self, send_body):
        try:
            body = resale.read_snapshot(resale.DB)
            status = HTTPStatus.OK
        except (OSError, sqlite3.Error, ValueError):
            body = {"error": "Yapral evidence is temporarily unavailable"}
            status = HTTPStatus.SERVICE_UNAVAILABLE
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_payload(status, "application/json", payload, send_body)

    def send_payload(self, status, content_type, payload, send_body):
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if send_body:
            self.wfile.write(payload)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=PORT, help="Local listening port")
    args = parser.parse_args()
    try:
        resale.seed()
    except (OSError, sqlite3.Error, ValueError) as error:
        print(f"Could not load Yapral seed evidence: {error}", file=sys.stderr)
    with ThreadingHTTPServer((HOST, args.port), Site) as server:
        print(f"Parcel Atlas is running on http://{HOST}:{server.server_port}/", flush=True)
        server.serve_forever()
