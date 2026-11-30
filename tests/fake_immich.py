"""A tiny in-process fake of the Immich endpoints Scan uses — smoke tests only.

Implements exactly the four calls immich_aging.immich makes, including cursor
pagination (one asset per page) and x-api-key auth checking.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

API_KEY = "test-key"


class FakeImmich:
    def __init__(self) -> None:
        self.persons: dict[str, dict] = {
            "Mom": {"id": "p-mom", "name": "Mom", "birthDate": "2010-01-01"}
        }
        self.assets: dict[str, dict] = {}
        self.faces: dict[str, list] = {}
        self.preview = b"\xff\xd8fake-jpeg-bytes"

    def add_asset(
        self,
        asset_id: str,
        *,
        vis: str = "timeline",
        taken: str = "2020-01-02T03:04:05.000Z",
        local: str = "2020-01-02T03:04:05.000+01:00",
        updated: str = "2026-01-01T00:00:00.000Z",
        person_ids: tuple[str, ...] = ("p-mom",),
        dims: tuple[int, int] | None = (1000, 800),
    ) -> None:
        self.assets[asset_id] = {
            "id": asset_id,
            "fileCreatedAt": taken,
            "localDateTime": local,
            "updatedAt": updated,
            "visibility": vis,
            "type": "IMAGE",
            "exifInfo": {"timeZone": "Europe/Berlin"},
        }
        self.faces[asset_id] = [
            {
                "id": f"f-{asset_id}-{pid}",
                "boundingBoxX1": 10,
                "boundingBoxY1": 20,
                "boundingBoxX2": 110,
                "boundingBoxY2": 120,
                "person": {"id": pid, "name": "Mom" if pid == "p-mom" else "Dad"},
                "sourceType": "machine-learning",
                **({"imageWidth": dims[0], "imageHeight": dims[1]} if dims else {}),
            }
            for pid in person_ids
        ]

    # -- server ---------------------------------------------------------------

    def start(self) -> str:
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def _send(self, code: int, body: bytes = b"", ctype: str = "application/json") -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if body:
                    self.wfile.write(body)

            def _auth(self) -> bool:
                if self.headers.get("x-api-key") != API_KEY:
                    self._send(401, b'{"error":"unauthorized"}')
                    return False
                return True

            def do_GET(self) -> None:  # noqa: N802 (http.server API)
                url = urlparse(self.path)
                if not self._auth():
                    return
                if url.path == "/api/search/person":
                    name = parse_qs(url.query).get("name", [""])[0]
                    person = outer.persons.get(name)
                    # v3.3.5 shape: a list of matches (possibly empty)
                    self._send(200, json.dumps([person] if person else []).encode())
                    return
                if url.path == "/api/faces":
                    asset_id = parse_qs(url.query).get("id", [""])[0]
                    self._send(200, json.dumps(outer.faces.get(asset_id, [])).encode())
                    return
                if url.path.startswith("/api/people/"):
                    pid = url.path.split("/")[-1]
                    person = next(
                        (p for p in outer.persons.values() if p.get("id") == pid), None
                    )
                    self._send(200, json.dumps(person).encode())
                    return
                parts = url.path.split("/")
                if len(parts) == 5 and parts[2] == "assets" and parts[4] == "thumbnail":
                    asset_id = parts[3]
                    if asset_id in outer.assets:
                        self._send(200, outer.preview + asset_id.encode(), "image/jpeg")
                        return
                    self._send(404)
                    return
                self._send(404)

            def do_POST(self) -> None:  # noqa: N802 (http.server API)
                url = urlparse(self.path)
                if not self._auth():
                    return
                if url.path == "/api/search/metadata":
                    length = int(self.headers.get("Content-Length", 0))
                    body = json.loads(self.rfile.read(length) or b"{}")
                    flt = body.get("filter", {})
                    vis_in = (flt.get("visibility") or {}).get("in") or []
                    person_ids = (flt.get("personIds") or {}).get("any") or []
                    matches = sorted(
                        (a for a in outer.assets.values()
                         if a["visibility"] in vis_in and "p-mom" in person_ids),
                        key=lambda a: a["fileCreatedAt"],
                    )
                    start = int(body["cursor"]) if body.get("cursor") else 0
                    page = matches[start:start + 1]
                    nxt = str(start + 1) if start + 1 < len(matches) else None
                    payload = {
                        "albums": [],
                        "assets": {
                            "total": len(page), "count": len(page), "items": page,
                            "facets": [], "nextPage": None, "nextCursor": nxt,
                        },
                    }
                    self._send(200, json.dumps(payload).encode())
                    return
                self._send(404)

            def log_message(self, *args: object) -> None:  # silence test output
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return f"http://127.0.0.1:{self.server.server_port}"

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
