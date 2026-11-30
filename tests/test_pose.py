"""Pose bookkeeping tests with a stubbed landmarker (no real ML in tests).

The stub exercises the status machinery (ok / no_face / too_small, unreadable
previews skipped, incremental skip, re-pose replace) and the euler convention
is pinned against a hand-built matrix.
"""
from __future__ import annotations

import math
import types

import cv2
import numpy as np

from immich_aging import db
from immich_aging.config import Config
from immich_aging.pose import euler_from_matrix, run_pose


def matrix_for(yaw_deg: float, pitch_deg: float) -> list[list[float]]:
    """Hand-built transform whose rotation block satisfies the WF-3 convention."""
    p = math.radians(pitch_deg)
    y = math.radians(yaw_deg)
    cp, sp, sy, cy = math.cos(p), math.sin(p), math.sin(y), math.cos(y)
    m = [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
    m[2][1] = -sp      # pitch = -asin(R21)
    m[2][0] = cp * sy  # yaw = atan2(R20, R22)
    m[2][2] = cp * cy
    return m


def test_euler_convention():
    yaw, pitch = euler_from_matrix(matrix_for(yaw_deg=5.0, pitch_deg=-3.0))
    assert abs(yaw - 5.0) < 1e-6
    assert abs(pitch - (-3.0)) < 1e-6


class _Landmark:
    def __init__(self, x: float, y: float) -> None:
        self.x, self.y = x, y


class FakeLandmarker:
    """Detects whenever the analyzed crop is at least 200px wide."""

    def __init__(self) -> None:
        self.calls = 0

    def detect(self, mp_image):
        self.calls += 1
        width = mp_image.numpy_view().shape[1]
        if width >= 200:
            landmarks = [_Landmark(0.1 + 0.8 * i / 9, 0.5) for i in range(10)]
            return types.SimpleNamespace(
                face_landmarks=[landmarks],
                facial_transformation_matrixes=[matrix_for(5.0, -3.0)],
            )
        return types.SimpleNamespace(face_landmarks=[], facial_transformation_matrixes=[])


def _seed(tmp_path, faces_spec):
    cfg = Config(
        db_path=str(tmp_path / "db.sqlite"),
        previews_dir=str(tmp_path / "previews"),
    )
    conn = db.connect(cfg.db_path)
    conn.execute("INSERT INTO persons (id, name, updated_at) VALUES ('p-alice', 'Alice', 'x')")
    previews = tmp_path / "previews"
    previews.mkdir(exist_ok=True)
    for asset_id, (w, h), faces, write_preview in faces_spec:
        conn.execute(
            """INSERT INTO assets (id, file_created_at, image_width, image_height,
                                   preview_path, missing_at)
               VALUES (?, '2020-01-01T00:00:00Z', ?, ?, ?, NULL)""",
            (asset_id, w, h, str(previews / f"{asset_id}.jpg")),
        )
        if write_preview:
            cv2.imwrite(str(previews / f"{asset_id}.jpg"), np.full((h, w, 3), 128, np.uint8))
        for n, (x1, y1, x2, y2) in enumerate(faces):
            conn.execute(
                """INSERT INTO faces (id, asset_id, person_id, x1, y1, x2, y2, source_type)
                   VALUES (?, ?, 'p-alice', ?, ?, ?, ?, 'machine-learning')""",
                (f"f-{asset_id}-{n}", asset_id, x1, y1, x2, y2),
            )
    conn.commit()
    conn.close()
    return cfg


class _TwoFaceLandmarker:
    """Two faces per crop: A small-ish cloud centered (0.2, 0.2), B a large
    cloud centered (0.8, 0.8) — to prove selection by bbox target."""

    def detect(self, mp_image):
        a = [_Landmark(0.2 + 0.01 * (i % 3), 0.2) for i in range(10)]
        b = [_Landmark(0.8 + 0.3 * ((i % 3) - 1), 0.8 + 0.3 * ((i % 2) - 0.5)) for i in range(10)]
        return types.SimpleNamespace(
            face_landmarks=[a, b],
            facial_transformation_matrixes=[matrix_for(5.0, -3.0), matrix_for(-7.0, 4.0)],
        )


def test_detect_face_picks_nearest_to_target():
    from immich_aging.pose import _face_center, detect_face
    import numpy as np
    crop = np.zeros((300, 300, 3), np.uint8)
    found = detect_face(crop, _TwoFaceLandmarker(), target=(0.78, 0.78))
    assert found is not None
    landmarks, yaw, pitch = found
    center = _face_center(landmarks)
    assert abs(center[0] - 0.8) < 0.15          # face B, not the neighbor
    assert abs(yaw - (-7.0)) < 0.01
    found_largest = detect_face(crop, _TwoFaceLandmarker(), target=None)
    _, yaw_l, _ = found_largest
    assert abs(yaw_l - (-7.0)) < 0.01           # no target → largest spread = B


def test_pose_statuses_and_increment(tmp_path) -> None:
    # original dims 4000x3000 in all cases
    cfg = _seed(
        tmp_path,
        [
            ("a-big", (4000, 3000), [(1000, 1000, 1800, 1800)], True),       # big face → ok
            ("a-small", (4000, 3000), [(1000, 1000, 1100, 1100)], True),     # 100px → too_small
            ("a-nopreview", (4000, 3000), [(1000, 1000, 1800, 1800)], False),  # no file → skipped
            ("a-hidden", (4000, 3000), [(1000, 1000, 1800, 1800)], True),    # soft-state missing → excluded
        ],
    )
    # a-hidden: preview file exists but the asset is soft-state missing → excluded
    conn = db.connect(cfg.db_path)
    conn.execute("UPDATE assets SET missing_at = 'now' WHERE id = 'a-hidden'")
    conn.commit()
    conn.close()

    counts = run_pose(cfg, "Alice", landmarker=FakeLandmarker())
    assert counts["faces"] == 3  # a-hidden's face is excluded by missing_at
    assert counts["ok"] == 1
    assert counts["too_small"] == 1
    assert counts["skipped_unreadable"] == 1
    assert counts["no_face"] == 0

    conn = db.connect(cfg.db_path)
    rows = {r["face_id"]: dict(r) for r in conn.execute("SELECT * FROM poses")}
    conn.close()
    ok = rows["f-a-big-0"]
    assert ok["status"] == "ok"
    assert abs(ok["yaw"] - 5.0) < 0.01 and abs(ok["pitch"] - (-3.0)) < 0.01
    assert rows["f-a-small-0"]["status"] == "too_small" and rows["f-a-small-0"]["yaw"] is None
    assert "f-a-nopreview-0" not in rows  # skipped, no row written

    # incremental: everything already posed → nothing recomputed
    counts2 = run_pose(cfg, "Alice", landmarker=FakeLandmarker())
    assert counts2["already_posed"] == 2 and counts2["ok"] == 0

    # re-pose: the pinned pair's rows are replaced (history of other methods intact)
    counts3 = run_pose(cfg, "Alice", re_pose=True, landmarker=FakeLandmarker())
    assert counts3["ok"] == 1 and counts3["too_small"] == 1
