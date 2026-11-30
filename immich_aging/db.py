"""SQLite database: schema, migrations, and upsert helpers.

Spec: docs/db-schema.md. Invariants enforced here:
- never DELETE (only insert, update, and soft-state `missing_at`);
- pose rows are immutable per (face, method, method_version);
- the schema evolves by versioned migration and is never recreated.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

MIGRATIONS: list[tuple[int, list[str]]] = [
    (
        1,
        [
            """CREATE TABLE IF NOT EXISTS schema_version (
                version INTEGER PRIMARY KEY,
                applied_at TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS persons (
                id TEXT PRIMARY KEY,
                name TEXT,
                updated_at TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS assets (
                id TEXT PRIMARY KEY,
                file_created_at TEXT,
                local_date_time TEXT,
                time_zone TEXT,
                image_width INTEGER,
                image_height INTEGER,
                type TEXT,
                visibility TEXT,
                immich_updated_at TEXT,
                preview_path TEXT,
                missing_at TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS faces (
                id TEXT PRIMARY KEY,
                asset_id TEXT REFERENCES assets(id),
                person_id TEXT REFERENCES persons(id),
                x1 INTEGER,
                y1 INTEGER,
                x2 INTEGER,
                y2 INTEGER,
                source_type TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS poses (
                face_id TEXT REFERENCES faces(id),
                method TEXT,
                method_version TEXT,
                yaw REAL,
                pitch REAL,
                computed_at TEXT,
                PRIMARY KEY (face_id, method, method_version)
            )""",
            """CREATE TABLE IF NOT EXISTS scan_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                started_at TEXT,
                finished_at TEXT,
                person_id TEXT,
                assets_seen INTEGER,
                assets_added INTEGER,
                assets_updated INTEGER,
                assets_marked_missing INTEGER,
                faces_added INTEGER,
                poses_computed INTEGER
            )""",
        ],
    ),
    (
        2,
        [
            # WF-3: spurious-face flagging — pose rows record what happened,
            # including 'no_face' (Immich bbox contained no landmarkable face)
            # and 'too_small' (bbox under the landmarking minimum). Angles stay
            # NULL for those; render reads only status = 'ok' rows.
            "ALTER TABLE poses ADD COLUMN status TEXT NOT NULL DEFAULT 'ok'",
        ],
    ),
    (
        3,
        [
            # WF-8: Immich's birthDate enables the chronological sanity rule
            # (faces dated before a Person's birth are excluded at render time).
            "ALTER TABLE persons ADD COLUMN birth_date TEXT",
        ],
    ),
    (
        4,
        [
            # Mislabel corrections (owner request): when a refreshed asset's
            # face payload no longer contains a previously-seen face id, the
            # association is soft-state marked (never deleted); renders and
            # pose ignore gone faces.
            "ALTER TABLE faces ADD COLUMN gone_at TEXT",
        ],
    ),
]


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    _migrate(conn)
    return conn


def schema_version(conn: sqlite3.Connection) -> int | None:
    row = conn.execute("SELECT MAX(version) AS v FROM schema_version").fetchone()
    return row["v"] if row else None


def _migrate(conn: sqlite3.Connection) -> None:
    table = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'schema_version'"
    ).fetchone()
    applied = (
        {row["version"] for row in conn.execute("SELECT version FROM schema_version")}
        if table
        else set()
    )
    for version, statements in MIGRATIONS:
        if version in applied:
            continue
        for statement in statements:
            conn.execute(statement)
        conn.execute(
            "INSERT INTO schema_version (version, applied_at) VALUES (?, ?)",
            (version, utcnow()),
        )
    conn.commit()


def upsert_person(
    conn: sqlite3.Connection, person_id: str, name: str | None, birth_date: str | None = None
) -> None:
    conn.execute(
        """
        INSERT INTO persons (id, name, birth_date, updated_at) VALUES (?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            name = excluded.name,
            birth_date = COALESCE(excluded.birth_date, persons.birth_date),
            updated_at = excluded.updated_at
        """,
        (person_id, name, birth_date, utcnow()),
    )


def upsert_asset(
    conn: sqlite3.Connection,
    *,
    asset_id: str,
    file_created_at: str | None,
    local_date_time: str | None,
    time_zone: str | None,
    image_width: int | None,
    image_height: int | None,
    type_: str | None,
    visibility: str | None,
    immich_updated_at: str | None,
    preview_path: str,
    missing_at: str | None = None,
) -> None:
    conn.execute(
        """
        INSERT INTO assets (id, file_created_at, local_date_time, time_zone,
                            image_width, image_height, type, visibility,
                            immich_updated_at, preview_path, missing_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            file_created_at = excluded.file_created_at,
            local_date_time = excluded.local_date_time,
            time_zone = excluded.time_zone,
            image_width = excluded.image_width,
            image_height = excluded.image_height,
            type = excluded.type,
            visibility = excluded.visibility,
            immich_updated_at = excluded.immich_updated_at,
            preview_path = excluded.preview_path,
            missing_at = excluded.missing_at
        """,
        (
            asset_id, file_created_at, local_date_time, time_zone,
            image_width, image_height, type_, visibility,
            immich_updated_at, preview_path, missing_at,
        ),
    )


def upsert_face(
    conn: sqlite3.Connection,
    *,
    face_id: str,
    asset_id: str,
    person_id: str | None,
    x1: int, y1: int, x2: int, y2: int,
    source_type: str | None,
) -> bool:
    """Insert/update a face; returns True when the face is newly added.
    Reappearing faces (a reassignment restored them) clear gone_at."""
    exists = conn.execute("SELECT 1 FROM faces WHERE id = ?", (face_id,)).fetchone()
    conn.execute(
        """
        INSERT INTO faces (id, asset_id, person_id, x1, y1, x2, y2, source_type, gone_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)
        ON CONFLICT(id) DO UPDATE SET
            asset_id = excluded.asset_id,
            person_id = excluded.person_id,
            x1 = excluded.x1,
            y1 = excluded.y1,
            x2 = excluded.x2,
            y2 = excluded.y2,
            source_type = excluded.source_type,
            gone_at = NULL
        """,
        (face_id, asset_id, person_id, x1, y1, x2, y2, source_type),
    )
    return exists is None


def mark_face_gone(conn: sqlite3.Connection, face_id: str) -> bool:
    """Soft-state a face that vanished from its asset's face payload."""
    cur = conn.execute(
        "UPDATE faces SET gone_at = ? WHERE id = ? AND gone_at IS NULL",
        (utcnow(), face_id),
    )
    return cur.rowcount > 0


def mark_missing(conn: sqlite3.Connection, asset_id: str) -> bool:
    """Soft-state an asset that vanished from the person's set. Never deletes."""
    cur = conn.execute(
        "UPDATE assets SET missing_at = ? WHERE id = ? AND missing_at IS NULL",
        (utcnow(), asset_id),
    )
    return cur.rowcount > 0


def start_scan_run(conn: sqlite3.Connection, person_id: str) -> int:
    cur = conn.execute(
        "INSERT INTO scan_runs (started_at, person_id) VALUES (?, ?)",
        (utcnow(), person_id),
    )
    conn.commit()
    assert cur.lastrowid is not None
    return cur.lastrowid


def finish_scan_run(conn: sqlite3.Connection, run_id: int, counts: dict) -> None:
    conn.execute(
        """
        UPDATE scan_runs SET finished_at = ?, assets_seen = ?, assets_added = ?,
            assets_updated = ?, assets_marked_missing = ?, faces_added = ?,
            poses_computed = ?
        WHERE id = ?
        """,
        (
            utcnow(),
            counts["assets_seen"], counts["assets_added"], counts["assets_updated"],
            counts["assets_marked_missing"], counts["faces_added"],
            counts["poses_computed"], run_id,
        ),
    )
    conn.commit()
