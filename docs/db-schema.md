# `immich-aging.db` — schema v1

Settled in WF-5 (2026-11-30); migrated to v2 in WF-3 (poses.status, 2026-11-30). The build implements exactly this; changes go through the map. Conventions: ids are Immich UUIDs where applicable; timestamps are ISO-8601 UTC text; booleans stored as integers; the schema is never recreated — it evolves by versioned migration.

## Tables

**`schema_version`** — `version INTEGER` (single row), `applied_at TEXT`. Migrations are small, idempotent, and applied automatically on open; the DB is never dropped or recreated.

**`persons`**
- `id TEXT PRIMARY KEY` (Immich person id)
- `name TEXT` (snapshot at scan time; Immich names can change)
- `updated_at TEXT`

**`assets`**
- `id TEXT PRIMARY KEY` (Immich asset id)
- `file_created_at TEXT` (authoritative capture timestamp, UTC — ordering)
- `local_date_time TEXT` (EXIF local time — month bucketing; may be NULL, fall back to `file_created_at`)
- `time_zone TEXT`
- `image_width INTEGER`, `image_height INTEGER` (source dims; bboxes are relative to these)
- `type TEXT` (IMAGE/VIDEO), `visibility TEXT` (as Immich returned it)
- `immich_updated_at TEXT` (revision stamp for incremental scan diffing)
- `preview_path TEXT` (path into the preview cache dir; file may need re-download on next scan if absent)
- `missing_at TEXT` (soft-state: set when the asset vanishes from the person's set; NULL while present)

**`faces`**
- `id TEXT PRIMARY KEY` (Immich face id)
- `asset_id TEXT REFERENCES assets(id)`
- `person_id TEXT REFERENCES persons(id)`
- `x1 INTEGER, y1 INTEGER, x2 INTEGER, y2 INTEGER` (bbox in source-pixel coords of the original dims)
- `source_type TEXT` (machine-learning | exif | manual)

**`poses`** — history kept; one immutable row per (face, method, method-version)
- `face_id TEXT REFERENCES faces(id)`
- `method TEXT`, `method_version TEXT`
- `status TEXT NOT NULL DEFAULT 'ok'` — `ok` | `no_face` | `too_small` (added in migration v2, WF-3: spurious-face flagging)
- `yaw REAL`, `pitch REAL` (degrees; roll deliberately absent; **NULL unless status = 'ok'**)
- `computed_at TEXT`
- `PRIMARY KEY (face_id, method, method_version)`
- Scan policy: rows written for the **target person's faces only** (backfillable for any face later without a schema change). Spurious Immich bboxes are recorded, not silently dropped — the Database shows which boxes held no face.

**`scan_runs`** — bookkeeping for the scan artifact itself
- `id INTEGER PRIMARY KEY AUTOINCREMENT`
- `started_at TEXT`, `finished_at TEXT`, `person_id TEXT`
- `assets_seen INTEGER, assets_added INTEGER, assets_updated INTEGER, assets_marked_missing INTEGER, faces_added INTEGER, poses_computed INTEGER`

## Invariants

1. **Never DELETE** from `persons`, `assets`, `faces`, `poses` — only insert, update, and set `missing_at`.
2. Render reads pose by the **method pinned in config** (latest `method_version` for that method, `status = 'ok'` rows only); switching methods never destroys old rows.
3. Bucketing groups by `local_date_time` day (fallback `file_created_at`), winnowed into `bucket_days` spans; ordering uses `file_created_at`.
4. Preview pixels live as JPEG files in the preview cache dir — never in the DB; `assets.preview_path` points at them.
5. The DB records **scans only** — render runs are not recorded (decision, 2026-11-30); reproducibility of a render comes from its config flags.
