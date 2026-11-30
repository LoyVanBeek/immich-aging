"""Thin Immich v3.2+ API client: x-api-key auth, nested search, cursor pagination.

Facts this is built on (WF-1, wayfinder/tickets):
- auth header is `x-api-key`;
- `POST /search/metadata` uses nested `filter` + `orderBy` + opaque `cursor`;
- a person's assets come from that search (there is no person→assets endpoint);
- `GET /faces?id=<assetId>` returns every face of one asset (bbox only — no pose);
- previews come from `GET /assets/{id}/thumbnail?size=preview`.
"""
from __future__ import annotations

import httpx

_PAGE_SIZE = 1000


class ImmichError(RuntimeError):
    pass


class ImmichClient:
    def __init__(self, base_url: str, api_key: str, timeout: float = 60.0):
        self._http = httpx.Client(
            base_url=base_url.rstrip("/") + "/api",
            headers={"x-api-key": api_key},
            timeout=timeout,
        )

    def close(self) -> None:
        self._http.close()

    # -- people ---------------------------------------------------------------

    def search_person(self, name: str) -> dict | None:
        response = self._http.get("/search/person", params={"name": name})
        self._check(response)
        return response.json()

    def get_person(self, person_id: str) -> dict:
        response = self._http.get(f"/people/{person_id}")
        self._check(response)
        return response.json()

    def list_people(self, max_pages: int = 10) -> list[dict]:
        people: list[dict] = []
        page = 1
        while page <= max_pages:
            response = self._http.get("/people", params={"page": page, "size": _PAGE_SIZE})
            self._check(response)
            payload = response.json()
            people.extend(payload.get("people", []))
            if not payload.get("hasNextPage"):
                break
            page += 1
        return people

    # -- assets ---------------------------------------------------------------

    def search_assets_by_person(
        self, person_id: str, include_archived: bool = True
    ) -> list[dict]:
        """All assets of one person, ordered by fileCreatedAt ascending.

        One call per cursor page with a visibility object filter (verified on
        Immich v3.3.5): `{"in": [...]}` selects timeline + archive and thereby
        excludes hidden/locked; trashed assets are excluded by the server by
        default. Note: `assets.total`/`count` are page-local echoes on v3.3.5 —
        never trusted here; pagination runs until nextCursor is null.
        """
        visibilities = ["timeline"] + (["archive"] if include_archived else [])
        body: dict = {
            "filter": {
                "personIds": {"any": [person_id]},
                "visibility": {"in": visibilities},
            },
            "orderBy": {"field": "fileCreatedAt", "direction": "asc"},
            "withExif": True,
            "size": _PAGE_SIZE,
        }
        assets: list[dict] = []
        seen: set[str] = set()
        cursor: str | None = None
        while True:
            if cursor:
                body["cursor"] = cursor
            response = self._http.post("/search/metadata", json=body)
            self._check(response)
            payload = response.json()
            for asset in _unwrap_assets(payload):
                if asset["id"] not in seen:
                    seen.add(asset["id"])
                    assets.append(asset)
            cursor = _next_cursor(payload)
            if not cursor:
                break
        return assets

    # -- faces & pixels -------------------------------------------------------

    def get_faces(self, asset_id: str) -> list[dict]:
        response = self._http.get("/faces", params={"id": asset_id})
        self._check(response)
        return response.json()

    def get_original(self, asset_id: str) -> bytes:
        response = self._http.get(f"/assets/{asset_id}/original")
        self._check(response)
        return response.content

    def get_preview(self, asset_id: str) -> bytes:
        response = self._http.get(
            f"/assets/{asset_id}/thumbnail", params={"size": "preview"}
        )
        self._check(response)
        return response.content

    # -- plumbing -------------------------------------------------------------

    def _check(self, response: httpx.Response) -> None:
        if response.status_code >= 400:
            request = response.request
            raise ImmichError(
                f"{request.method} {request.url} -> {response.status_code}: "
                f"{response.text[:300]}"
            )


def _unwrap_assets(payload: object) -> list[dict]:
    """Defensive parse: handles `{assets: [...]}` and `{assets: {items: []}}`."""
    if isinstance(payload, dict):
        assets = payload.get("assets", payload)
    else:
        assets = payload
    if isinstance(assets, dict):
        assets = assets.get("items", [])
    return assets if isinstance(assets, list) else []


def _next_cursor(payload: object) -> str | None:
    """Cursor lives inside the `assets` object on v3.3.5; top level elsewhere."""
    if isinstance(payload, dict):
        assets = payload.get("assets")
        if isinstance(assets, dict):
            cursor = assets.get("nextCursor")
            if cursor:
                return cursor
            return assets.get("nextPage")
        return payload.get("nextCursor")
    return None
