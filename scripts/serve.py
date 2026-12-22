"""Serve the site locally with the headers of site/vercel.json: python scripts/serve.py [port]"""
import http.server
import json
import sys
from functools import partial
from pathlib import Path

SITE = Path(__file__).resolve().parents[1] / "site"


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm"}

    def end_headers(self):
        for h in json.loads((SITE / "vercel.json").read_text())["headers"][0]["headers"]:
            self.send_header(h["key"], h["value"])
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8790
    http.server.ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(SITE))).serve_forever()
