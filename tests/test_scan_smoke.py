"""Smoke tests: scan against the fake Immich server proves the Database contract.

Covers (per docs/db-schema.md): incremental add/update, all-faces storage,
preview files, cursor pagination, and soft-state missing (never delete).
"""
from __future__ import annotations

import sqlite3

from immich_aging.config import Config
from immich_aging.db import connect, schema_version
from immich_aging.scan import run_scan

from .fake_immich import FakeImmich


def _cfg(url: str, tmp_path) -> Config:
    return Config(
        base_url=url,
        api_key="test-key",
        db_path=str(tmp_path / "db.sqlite"),
        previews_dir=str(tmp_path / "previews"),
    )


def test_schema_migrates_to_latest(tmp_path) -> None:
    conn = connect(str(tmp_path / "fresh.sqlite"))
    # v1 initial; v2 poses.status (WF-3); v3 persons.birth_date (WF-8);
    # v4 faces.gone_at (mislabel corrections)
    assert schema_version(conn) == 4
    conn.close()


def test_scan_incremental_and_softstate(tmp_path) -> None:
    fake = FakeImmich()
    fake.add_asset("a1", person_ids=("p-mom", "p-dad"))  # timeline: Mom + Dad faces
    fake.add_asset("a2", vis="archive")                  # archived, Mom face
    url = fake.start()
    try:
        cfg = _cfg(url, tmp_path)
        conn = sqlite3.connect(cfg.db_path)
        conn.row_factory = sqlite3.Row

        # run 1: everything is new
        s1 = run_scan(cfg, "Mom")
        assert s1["assets_seen"] == 2
        assert s1["assets_added"] == 2
        assert s1["faces_added"] == 3
        assert s1["assets_updated"] == 0
        # all faces stored, not just the target person's
        person_ids = {r["person_id"] for r in conn.execute("SELECT person_id FROM faces")}
        assert person_ids == {"p-mom", "p-dad"}
        # previews on disk
        assert len(list((tmp_path / "previews").glob("*.jpg"))) == 2
        # person + embedded persons recorded; birthDate captured
        names = {r["name"] for r in conn.execute("SELECT name FROM persons")}
        assert names == {"Mom", "Dad"}
        birth = conn.execute(
            "SELECT birth_date FROM persons WHERE id = 'p-mom'"
        ).fetchone()["birth_date"]
        assert birth == "2010-01-01"

        # run 2: one new asset, one changed asset — nothing duplicated
        fake.add_asset("a3", taken="2021-06-01T10:00:00.000Z", local="2021-06-01T12:00:00.000+02:00")
        fake.assets["a2"]["updatedAt"] = "2026-02-02T00:00:00.000Z"
        s2 = run_scan(cfg, "Mom")
        assert s2["assets_added"] == 1
        assert s2["assets_updated"] == 1
        assert s2["faces_added"] == 1  # only a3's face is new
        assert conn.execute("SELECT COUNT(*) c FROM faces").fetchone()["c"] == 4

        # run 3: a2 vanishes from Mom's set → soft-state, never delete
        del fake.assets["a2"]
        s3 = run_scan(cfg, "Mom")
        assert s3["assets_marked_missing"] == 1
        row = conn.execute("SELECT missing_at FROM assets WHERE id = 'a2'").fetchone()
        assert row["missing_at"] is not None
        assert conn.execute(
            "SELECT COUNT(*) c FROM faces WHERE asset_id = 'a2'"
        ).fetchone()["c"] == 1  # history kept

        # run 4: Dad's face vanishes from a1's payload (mislabel corrected
        # away / face deleted) → soft-state gone, Mom's face unaffected
        del fake.faces["a1"][1]  # index 1 = Dad
        fake.assets["a1"]["updatedAt"] = "2026-03-01T00:00:00.000Z"
        s4 = run_scan(cfg, "Mom")
        assert s4["faces_added"] == 0
        dad = conn.execute(
            "SELECT gone_at FROM faces WHERE id = 'f-a1-p-dad'"
        ).fetchone()
        mom = conn.execute(
            "SELECT gone_at FROM faces WHERE id = 'f-a1-p-mom'"
        ).fetchone()
        assert dad["gone_at"] is not None and mom["gone_at"] is None

        # run 5: the face reappears (correction reversed) → mark cleared
        fake.faces["a1"].append(
            {
                "id": "f-a1-p-dad",
                "boundingBoxX1": 10, "boundingBoxY1": 20,
                "boundingBoxX2": 110, "boundingBoxY2": 120,
                "person": {"id": "p-dad", "name": "Dad"},
                "sourceType": "machine-learning",
                "imageWidth": 1000, "imageHeight": 800,
            }
        )
        fake.assets["a1"]["updatedAt"] = "2026-03-02T00:00:00.000Z"
        run_scan(cfg, "Mom")
        dad = conn.execute(
            "SELECT gone_at, person_id FROM faces WHERE id = 'f-a1-p-dad'"
        ).fetchone()
        assert dad["gone_at"] is None and dad["person_id"] == "p-dad"

        # run 6: faces payload carries NO dims → dims stay NULL (never an
        # EXIF fallback — EXIF is the wrong bbox basis, the mislabel bug)
        fake.add_asset(
            "a6",
            dims=None,
            taken="2022-01-01T00:00:00.000Z",
            local="2022-01-01T01:00:00.000+01:00",
            updated="2026-01-05T00:00:00.000Z",
        )
        run_scan(cfg, "Mom")
        row = conn.execute("SELECT image_width FROM assets WHERE id = 'a6'").fetchone()
        assert row["image_width"] is None

        # run 7: refresh-asset — faces refetched regardless of updatedAt;
        # dims-basis correction and a person reassignment both propagate
        for face in fake.faces["a6"]:
            face["imageWidth"], face["imageHeight"] = 2000, 1000
            face["person"] = {"id": "p-dad", "name": "Dad"}
        s7 = run_scan(cfg, "Mom", refresh_assets=["a6"])
        assert s7["assets_updated"] == 1
        row = conn.execute("SELECT image_width FROM assets WHERE id = 'a6'").fetchone()
        assert row["image_width"] == 2000
        face = conn.execute(
            "SELECT person_id, gone_at FROM faces WHERE asset_id = 'a6'"
        ).fetchone()
        assert face["person_id"] == "p-dad" and face["gone_at"] is None

        conn.close()
    finally:
        fake.stop()
