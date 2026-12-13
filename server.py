"""Serve Parcel Atlas at http://127.0.0.1:54690/ with the Maps key from .env."""
from html import escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse
import json
import sqlite3
import sys
from urllib.parse import parse_qs, urlsplit

import auctions
import resale
import resale_audit
import resale_coverage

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
    "auctions.html": "text/html",
    "auctions.js": "text/javascript",
    "auctions.css": "text/css",
}
AREAS_PATH = "/api/v1/areas"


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

    def valid_host(self):
        port = self.server.server_port
        if self.headers.get("Host") in {f"{HOST}:{port}", f"localhost:{port}"}:
            return True
        self.send_error(HTTPStatus.BAD_REQUEST)
        return False

    def serve_asset(self, send_body):
        if not self.valid_host():
            return
        target = urlsplit(self.path)
        path = target.path
        if path == "/api/v1/auctions" or path.startswith("/api/v1/auctions/"):
            self.serve_auctions(target, send_body)
            return
        if path == AREAS_PATH:
            self.send_json(HTTPStatus.OK, resale_coverage.coverage_matrix(database=resale.DB), send_body)
            return
        if path == AREAS_PATH + "/locate":
            self.serve_location(target.query, send_body)
            return
        if path.startswith(AREAS_PATH + "/"):
            identifier, _, view = path.removeprefix(AREAS_PATH + "/").partition("/")
            if identifier in resale_coverage.LOCATIONS and view in {"evidence", "estimates"}:
                self.serve_resale(identifier, send_body, estimates_only=view == "estimates")
            elif identifier in resale_audit.AUCTION_AREAS and view == "estimates":
                self.send_json(HTTPStatus.OK, resale_audit.outside_pilot(identifier), send_body)
            else:
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "Area not found"}, send_body)
            return
        name = "index.html" if path == "/" else path.removeprefix("/")
        if name not in ASSETS:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            payload = (ROOT / "web" / name).read_bytes()
            if name in {"index.html", "auctions.html"}:
                placeholder = '<meta name="google-maps-api-key" content="">'
                configured = f'<meta name="google-maps-api-key" content="{escape(browser_key(), quote=True)}">'
                html = payload.decode("utf-8-sig").replace(placeholder, configured, 1)
                if name == "index.html":
                    points = [resale_coverage.geography(area_id) for area_id in resale_coverage.LOCATIONS]
                    catalog = json.dumps(points).replace("<", "\\u003c")
                    marker = '<script type="application/json" id="resale-areas">[]</script>'
                    html = html.replace(marker, marker.replace("[]", catalog), 1)
                payload = html.encode("utf-8")
        except OSError:
            self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        self.send_payload(HTTPStatus.OK, ASSETS[name], payload, send_body)

    def auction_catalog(self, send_body):
        try:
            return auctions.load_catalog()
        except (OSError, ValueError, KeyError, TypeError):
            self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "Auction catalog is unavailable"}, send_body)
            return None

    def serve_auctions(self, target, send_body):
        catalog = self.auction_catalog(send_body)
        if catalog is None:
            return
        records, sources = catalog
        if target.path == "/api/v1/auctions":
            try:
                filters = {key: values[-1] for key, values in parse_qs(target.query, max_num_fields=20).items()}
                lots = auctions.matching_lots(records, filters)
            except ValueError as error:
                self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)}, send_body)
                return
            facets = {key: sorted({lot[key] for lot in records.values()}) for key in ("issuer", "tenure", "land_class")}
            self.send_json(HTTPStatus.OK, {"lots": lots, "sources": sources, "filters": facets}, send_body)
            return
        identifier = target.path.removeprefix("/api/v1/auctions/")
        if identifier not in records:
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "Auction lot not found"}, send_body)
            return
        self.send_json(HTTPStatus.OK, auctions.view_of(records[identifier]), send_body)

    def do_POST(self):
        if not self.valid_host():
            return
        path = urlsplit(self.path).path
        if not path.startswith("/api/v1/auctions/") or not path.endswith("/bid-ceiling"):
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "Worksheet not found"})
            return
        catalog = self.auction_catalog(True)
        if catalog is None:
            return
        records, _ = catalog
        identifier = path.removeprefix("/api/v1/auctions/").removesuffix("/bid-ceiling")
        if identifier not in records:
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "Auction lot not found"})
            return
        lot = auctions.view_of(records[identifier])
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 8192 or self.headers.get_content_type() != "application/json":
                raise ValueError("Provide a JSON worksheet under 8 KiB")
            request = json.loads(self.rfile.read(size))
            if not isinstance(request, dict):
                raise ValueError("Expected a worksheet object")
            if request.get("terms_version") != lot["version"]:
                self.send_json(HTTPStatus.CONFLICT, {"error": "Auction terms changed. Reopen the lot and retry."})
                return
            if lot["stage"] != "upcoming":
                self.send_json(HTTPStatus.CONFLICT, {"error": "Registration is closed or this attempt is inactive."})
                return
            result = auctions.bid_ceiling(lot, request)
        except (ValueError, UnicodeError) as error:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        self.send_json(HTTPStatus.OK, result)

    def send_json(self, status, body, send_body=True):
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_payload(status, "application/json", payload, send_body)

    def serve_location(self, query, send_body):
        try:
            coordinates = parse_qs(query, strict_parsing=True, max_num_fields=2)
            if set(coordinates) != {"lat", "lng"}:
                raise ValueError
            (lat,), (lng,) = coordinates["lat"], coordinates["lng"]
            result = resale_coverage.locate(float(lat), float(lng))
        except (ValueError, OverflowError):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "Provide valid latitude and longitude"}, send_body)
            return
        self.send_json(HTTPStatus.OK, result, send_body)

    def serve_resale(self, area_id, send_body, *, estimates_only=False):
        try:
            snapshot, audit = resale_coverage.area_evidence(area_id, database=resale.DB)
            body = audit if estimates_only else {
                **snapshot, "area": audit["area"], "snapshot_id": audit["snapshot_id"], "audit": audit,
                "current_rate_status": audit["current_rate"]["status"],
                "forecast_status": audit["resale_12m"]["status"],
            }
            status = HTTPStatus.OK
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
            name = resale_coverage.geography(area_id)["name"]
            body = {"error": f"{name} evidence is temporarily unavailable"}
            status = HTTPStatus.SERVICE_UNAVAILABLE
        self.send_json(status, body, send_body)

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
