"""Scan: pull a Person's assets, all faces, and preview pixels into the Database.

Incremental by design and never destructive (docs/db-schema.md):
- new assets are added, changed assets (Immich `updatedAt` moved) are refreshed;
- assets that vanish from the person's set are soft-state marked (`missing_at`);
- all faces of every scanned asset are stored, with their person assignments;
- pose is NOT computed here (WF-7 does that) — scan is pure data acquisition.
"""
from __future__ import annotations

import time
from pathlib import Path

from . import db
from .config import Config
from .immich import ImmichClient


def resolve_person(client: ImmichClient, name: str) -> dict:
    result = client.search_person(name)
    matches: list[dict] = []
    if isinstance(result, dict) and result.get("id"):
        return result
    if isinstance(result, list):
        matches = [p for p in result if p.get("id")]
    if not matches:
        people = client.list_people()
        named = [p for p in people if (p.get("name") or "").strip()]
        matches = [p for p in named if name.lower() in p["name"].lower()]
    exact = [p for p in matches if (p.get("name") or "").lower() == name.lower()]
    if len(exact) == 1:
        return exact[0]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        known = ", ".join(sorted(_known_names(client))[:20]) or "(none)"
        raise SystemExit(f"Person {name!r} not found on the server. Known people: {known}")
    names = ", ".join(sorted((p.get("name") or "?") for p in matches))
    raise SystemExit(f"Person {name!r} is ambiguous: {names}. Be more specific.")


def _known_names(client: ImmichClient) -> list[str]:
    return [p["name"] for p in client.list_people() if (p.get("name") or "").strip()]


def _asset_fields(asset: dict, dims: tuple[int, int] | None) -> dict:
    exif = asset.get("exifInfo") or {}
    return {
        "asset_id": asset["id"],
        "file_created_at": asset.get("fileCreatedAt"),
        "local_date_time": asset.get("localDateTime"),
        "time_zone": exif.get("timeZone"),
        # dims MUST come from the faces payload — bbox coords are relative to
        # that basis (Immich's ML runs downscaled, so it differs from EXIF).
        # EXIF dims are never a substitute (WF-8 lesson, mislabeled frames).
        "image_width": dims[0] if dims else None,
        "image_height": dims[1] if dims else None,
        "type_": asset.get("type"),
        "visibility": asset.get("visibility"),
        "immich_updated_at": asset.get("updatedAt"),
    }


def run_scan(
    cfg: Config,
    person_name: str,
    refresh_assets: list[str] | None = None,
    refresh_all: bool = False,
) -> dict:
    """refresh_assets/refresh_all force a faces refetch regardless of
    updatedAt — person reassignments and dims-basis changes don't bump
    the asset timestamp, so this is the tool behind label corrections."""
    client = ImmichClient(cfg.base_url, cfg.api_key)
    conn = db.connect(cfg.db_path)
    previews = Path(cfg.previews_dir)
    previews.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()

    try:
        person = resolve_person(client, person_name)
        person_id = person["id"]
        birth_date = person.get("birthDate")
        if not birth_date:
            birth_date = (client.get_person(person_id) or {}).get("birthDate")
        db.upsert_person(conn, person_id, person.get("name"), birth_date)
        run_id = db.start_scan_run(conn, person_id)

        remote = client.search_assets_by_person(
            person_id, include_archived=cfg.include_archived
        )
        remote_by_id = {a["id"]: a for a in remote}

        previously_seen = {
            row["id"]: row
            for row in conn.execute(
                """
                SELECT a.* FROM assets a
                WHERE a.id IN (SELECT DISTINCT asset_id FROM faces WHERE person_id = ?)
                """,
                (person_id,),
            )
        }
        refresh_set = set(refresh_assets or [])

        counts = {
            "assets_seen": len(remote_by_id),
            "assets_added": 0,
            "assets_updated": 0,
            "assets_marked_missing": 0,
            "faces_added": 0,
            "poses_computed": 0,
        }

        for asset in remote:  # server already ordered by fileCreatedAt asc
            asset_id = asset["id"]
            existing = previously_seen.get(asset_id)
            preview_path = previews / f"{asset_id}.jpg"
            needs_refresh = existing is None or (
                existing["immich_updated_at"] != asset.get("updatedAt")
            ) or refresh_all or asset_id in refresh_set

            faces_payload: list[dict] | None = None
            if needs_refresh:
                faces_payload = client.get_faces(asset_id)
                # mislabel corrections: diff the fresh payload against stored
                # face ids — vanished faces are soft-state marked, reappearing
                # ones (upsert below) clear the mark
                fresh_ids = {f["id"] for f in faces_payload}
                for stored in conn.execute(
                    "SELECT id, gone_at FROM faces WHERE asset_id = ?", (asset_id,)
                ):
                    if stored["id"] not in fresh_ids:
                        db.mark_face_gone(conn, stored["id"])

            dims = None
            for face in faces_payload or []:
                if face.get("imageWidth") and face.get("imageHeight"):
                    dims = (face["imageWidth"], face["imageHeight"])
                    break

            if existing is None:
                counts["assets_added"] += 1
            elif needs_refresh or existing["missing_at"] is not None:
                counts["assets_updated"] += 1

            db.upsert_asset(
                conn,
                preview_path=str(preview_path),
                missing_at=None,  # present again (or first sight) → clear staleness
                **_asset_fields(asset, dims),
            )

            for face in faces_payload or []:
                embedded = face.get("person") or {}
                if embedded.get("id"):
                    db.upsert_person(conn, embedded["id"], embedded.get("name"))
                if db.upsert_face(
                    conn,
                    face_id=face["id"],
                    asset_id=asset_id,
                    person_id=embedded.get("id"),
                    x1=face.get("boundingBoxX1", 0),
                    y1=face.get("boundingBoxY1", 0),
                    x2=face.get("boundingBoxX2", 0),
                    y2=face.get("boundingBoxY2", 0),
                    source_type=face.get("sourceType"),
                ):
                    counts["faces_added"] += 1

            if not preview_path.exists() or needs_refresh:
                preview_path.write_bytes(client.get_preview(asset_id))

            conn.commit()

        for asset_id, row in previously_seen.items():
            if asset_id not in remote_by_id and row["missing_at"] is None:
                if db.mark_missing(conn, asset_id):
                    counts["assets_marked_missing"] += 1
        conn.commit()

        counts["elapsed_s"] = round(time.monotonic() - started, 1)
        db.finish_scan_run(conn, run_id, counts)
        counts["person"] = f"{person.get('name') or person_name} ({person_id})"
        return counts
    finally:
        conn.close()
        client.close()
