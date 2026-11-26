"""Serve the interactive Pitch Sequencing Lab on localhost."""

import argparse
import csv
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from common import MIN_SEASON, ROOT, current_season
from pipeline import run_pipeline
from pull_data import SourceError, player_search


ASSETS = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/charts.js": ("charts.js", "text/javascript"),
    "/chain.js": ("chain.js", "text/javascript"),
    "/chain.css": ("chain.css", "text/css"),
    "/home.css": ("home.css", "text/css"),
    "/pitching-delivery.jpg": ("pitching-delivery.jpg", "image/jpeg"),
    "/fonts/barlow-condensed-700.woff2": ("fonts/barlow-condensed-700.woff2", "font/woff2"),
    "/fonts/dm-sans.woff2": ("fonts/dm-sans.woff2", "font/woff2"),
}
CSP = "default-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"


class Dashboard(BaseHTTPRequestHandler):
    def reply(self, status, content, media_type):
        self.send_response(status)
        content_type = f"{media_type}; charset=utf-8" if media_type.startswith(("text/", "application/json")) else media_type
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Referrer-Policy", "no-referrer")
        try:
            self.end_headers()
            self.wfile.write(content)
        except ConnectionError:
            pass  # The browser may cancel a superseded player lookup.

    def json(self, status, value):
        self.reply(status, json.dumps(value, allow_nan=False).encode("utf-8"), "application/json")

    def do_GET(self):
        port = self.server.server_port
        localhost = {"localhost", "127.0.0.1", f"localhost:{port}", f"127.0.0.1:{port}"}
        hosts = self.headers.get_all("Host", [])
        if len(hosts) != 1 or hosts[0].lower() not in localhost:
            self.json(403, {"error": "Open the dashboard directly on localhost."})
            return
        target = urlsplit(self.path)
        asset = ASSETS.get(target.path)
        if asset:
            filename, media_type = asset
            self.reply(200, (ROOT / "web" / filename).read_bytes(), media_type)
            return
        if self.headers.get("Sec-Fetch-Site") not in {None, "none", "same-origin"}:
            self.json(403, {"error": "Open the dashboard directly on localhost."})
            return
        query = {key: values[-1] for key, values in parse_qs(target.query).items()}
        try:
            if target.path == "/api/config":
                self.json(200, {"minSeason": MIN_SEASON, "maxSeason": current_season(), "hasModel": bool(self.server.model)})
            elif target.path == "/api/model" and self.server.model:
                self.json(200, self.server.model)
            elif target.path == "/api/players":
                self.json(200, player_search(query.get("q", ""))[:12])
            elif target.path == "/api/analysis":
                model, _ = run_pipeline(query.get("pitcher", ""), int(query["start"]), int(query["end"]),
                                        int(query.get("min_samples", 10)), data_dir=self.server.data_dir)
                self.json(200, model)
            else:
                self.json(404, {"error": "Page not found."})
        except KeyError:
            self.json(400, {"error": "Enter start and end seasons."})
        except ValueError as error:
            self.json(400, {"error": str(error)})
        except SourceError as error:
            self.json(502, {"error": str(error)})
        except (csv.Error, OSError) as error:
            self.log_error("%s", error)
            self.json(500, {"error": "Could not read or save the analysis on disk."})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--model", type=Path, help="Start with a previously generated model JSON")
    args = parser.parse_args()
    try:
        model = json.loads(args.model.read_text(encoding="utf-8")) if args.model else None
        if model and not {"datasets", "audit", "pitcher", "minimum"}.issubset(model):
            raise ValueError("Supply a model JSON produced by run_model.py or pipeline.py.")
        with ThreadingHTTPServer(("127.0.0.1", args.port), Dashboard) as server:
            server.data_dir = args.data_dir
            server.model = model
            print(f"Pitch Sequencing Lab  http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
