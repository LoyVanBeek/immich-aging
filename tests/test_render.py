"""Render tests: the eye-levelling affine is pinned numerically, and stubbed
client+landmarker runs exercise cluster pick, bucketing, winner selection,
frames, the sweep track, and the manifest artifacts.

The stub landmarker answers for any crop (478 landmarks, iris centroids placed
at 0.30/0.70 x). The stub client serves a real 4000x3000 original so bbox
coords (in original dims) line up with scale 1.0.
"""
from __future__ import annotations

import csv

import cv2
import numpy as np
import types

from immich_aging import db
from immich_aging.config import Config
from immich_aging.render import _eye_affine, run_render

METHOD, VERSION = "m", "1"


class _Landmark:
    def __init__(self, x: float, y: float) -> None:
        self.x, self.y = x, y


def _face_landmarks():
    landmarks = [_Landmark(0.5, 0.5) for _ in range(478)]
    for i in (468, 469, 470, 471, 472):  # subject's right eye → image left
        landmarks[i] = _Landmark(0.30 + 0.01 * (i % 3), 0.50)
    for i in (473, 474, 475, 476, 477):  # subject's left eye → image right
        landmarks[i] = _Landmark(0.70 - 0.01 * (i % 3), 0.50)
    return landmarks


class _RenderLandmarker:
    def detect(self, mp_image):
        return types.SimpleNamespace(
            face_landmarks=[_face_landmarks()],
            facial_transformation_matrixes=[],
        )


class _StubClient:
    """Originals only; bytes are a decodable 4000x3000 gray JPEG."""

    def __init__(self) -> None:
        image = np.full((3000, 4000, 3), 110, np.uint8)
        ok, buf = cv2.imencode(".jpg", image)
        assert ok
        self._bytes = buf.tobytes()

    def get_original(self, asset_id: str) -> bytes:
        return self._bytes


def test_eye_affine_levels_and_scales():
    frame = 512
    affine = _eye_affine((200, 300), (600, 340), frame)
    points = np.array([[[200, 300]], [[600, 340]]], dtype=np.float64)
    out = cv2.transform(points, affine)
    left, right = out[0][0], out[1][0]
    assert abs(left[1] - right[1]) < 0.01          # eyes level
    target = 0.40 * frame
    assert abs((right[0] - left[0]) - target) < 0.01  # interocular scaled
    assert abs(left[0] - (frame / 2 - target / 2)) < 0.01
    assert abs(right[1] - 0.42 * frame) < 0.01     # eye line at EYE_HEIGHT_FRAC


def _seed(tmp_path) -> Config:
    cfg = Config(
        db_path=str(tmp_path / "db.sqlite"),
        previews_dir=str(tmp_path / "previews"),
        output_dir=str(tmp_path / "out"),
        pose_method=METHOD,
        pose_method_version=VERSION,
    )
    conn = db.connect(cfg.db_path)
    conn.execute(
        "INSERT INTO persons (id, name, birth_date, updated_at) "
        "VALUES ('p-alice', 'Alice', '2020-01-01', 'x')"
    )
    previews = tmp_path / "previews"
    previews.mkdir(exist_ok=True)
    spec = {
        # asset: (local_date, yaw) — a1 gets two faces: one in-cluster, one far
        "a1": ("2020-01-05T10:00:00", 2.0),
        "a2": ("2020-02-05T10:00:00", 3.0),
        "a3": ("2020-03-05T10:00:00", 2.5),
        "a4": ("2020-02-06T10:00:00", 40.0),  # its own tiny cluster, less coverage
    }
    for asset_id, (date, yaw) in spec.items():
        conn.execute(
            """INSERT INTO assets (id, file_created_at, local_date_time, image_width,
                                   image_height, preview_path, missing_at)
               VALUES (?, ?, ?, 4000, 3000, ?, NULL)""",
            (asset_id, date, date, str(previews / f"{asset_id}.jpg")),
        )
        cv2.imwrite(str(previews / f"{asset_id}.jpg"), np.full((600, 800, 3), 128, np.uint8))
        n = 2 if asset_id == "a1" else 1
        for k in range(n):
            conn.execute(
                """INSERT INTO faces (id, asset_id, person_id, x1, y1, x2, y2, source_type)
                   VALUES (?, ?, 'p-alice', 1000, 1000, 1800, 1800, 'machine-learning')""",
                (f"f-{asset_id}-{k}", asset_id),
            )
            conn.execute(
                """INSERT INTO poses (face_id, method, method_version, status,
                                      yaw, pitch, computed_at)
                   VALUES (?, ?, ?, 'ok', ?, 0.0, 'x')""",
                (f"f-{asset_id}-{k}", METHOD, VERSION, yaw),
            )
    conn.commit()
    conn.close()
    return cfg


def test_exif_orientation_and_transform():
    from immich_aging.render import _apply_orientation, _exif_orientation

    def _app1(orientation: int) -> bytes:
        tiff = b"II" + (42).to_bytes(2, "little") + (8).to_bytes(4, "little")
        entry = (
            (274).to_bytes(2, "little") + (3).to_bytes(2, "little")
            + (1).to_bytes(4, "little") + orientation.to_bytes(2, "little") + b"\x00\x00"
        )
        ifd = (1).to_bytes(2, "little") + entry + (0).to_bytes(4, "little")
        exif = b"Exif\x00\x00" + tiff + ifd
        return b"\xff\xe1" + (len(exif) + 2).to_bytes(2, "big") + exif

    jpeg = b"\xff\xd8" + _app1(6) + b"\xff\xdb" + bytes([0, 67]) + b"\x00" * 67 + b"\xff\xd9"
    assert _exif_orientation(jpeg) == 6
    assert _exif_orientation(b"\xff\xd8\xff\xd9") == 0
    assert _exif_orientation(b"not-a-jpeg-at-all") == 0

    image = np.arange(24, dtype=np.uint8).reshape(2, 3, 4)
    assert (cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE) ==
            _apply_orientation(image, 6)).all()
    assert (cv2.flip(image, 1) == _apply_orientation(image, 2)).all()
    assert (_apply_orientation(image, 1) == image).all()
    assert (_apply_orientation(image, 0) == image).all()


def test_render_clusters_buckets_and_frames(tmp_path) -> None:
    cfg = _seed(tmp_path)
    counts = run_render(
        cfg, "Alice", client=_StubClient(), landmarker=_RenderLandmarker()
    )
    # one cluster with 3 months beats the yaw-40 cluster with 1; a1's two faces
    # (both yaw≈2) both join it
    assert counts["track"] == "constant"
    assert counts["faces_in_pool"] == 4
    assert counts["frames"] == 3
    assert counts["winners"] == ["a1", "a2", "a3"]  # chronological buckets

    frames = sorted((tmp_path / "out" / "Alice").glob("*/frames/*.jpg"))
    assert len(frames) == 3
    for frame in frames:
        img = cv2.imread(str(frame))
        assert img.shape == (512, 512, 3)

    manifest_path = next((tmp_path / "out" / "Alice").glob("*/manifest.csv"))
    lines = manifest_path.read_text(encoding="utf-8").strip().splitlines()
    assert lines[0] == "frame,asset_id,date,yaw,pitch,target_yaw,url"
    assert len(lines) == 4
    assert "a1" in lines[1] and "photos/a1" in lines[1]   # deep link column
    assert "a3" in lines[3]

    sheet_path = next((tmp_path / "out" / "Alice").glob("*/manifest.html"))
    sheet = sheet_path.read_text(encoding="utf-8")
    assert "photos/a1" in sheet and "photos/a3" in sheet
    assert sheet.count("data:image/jpeg;base64,") == 3    # embedded thumbnails
    assert "aging frames" in sheet


def test_sweep_track_pans_targets(tmp_path) -> None:
    cfg = Config(
        db_path=str(tmp_path / "db.sqlite"),
        previews_dir=str(tmp_path / "previews"),
        output_dir=str(tmp_path / "out"),
        pose_method=METHOD,
        pose_method_version=VERSION,
        track="sweep",
        sweep_start_yaw=-30.0,
        sweep_end_yaw=30.0,
        bucket_days=30,
        max_spread_deg=15.0,
    )
    conn = db.connect(cfg.db_path)
    conn.execute(
        "INSERT INTO persons (id, name, birth_date, updated_at) "
        "VALUES ('p-alice', 'Alice', '2020-01-01', 'x')"
    )
    previews = tmp_path / "previews"
    previews.mkdir(exist_ok=True)
    spec = {  # asset: (local_date, yaw) — targets pan −30° → 0° → +30°
        "a1": ("2020-01-05T10:00:00", -25.0),
        "a2": ("2020-02-05T10:00:00", 2.0),
        "a3": ("2020-03-05T10:00:00", 28.0),
        "a4": ("2020-03-06T10:00:00", -10.0),  # never within 15° of a target
    }
    for asset_id, (date_str, yaw) in spec.items():
        conn.execute(
            """INSERT INTO assets (id, file_created_at, local_date_time, image_width,
                                   image_height, preview_path, missing_at)
               VALUES (?, ?, ?, 4000, 3000, ?, NULL)""",
            (asset_id, date_str, date_str, str(previews / f"{asset_id}.jpg")),
        )
        cv2.imwrite(str(previews / f"{asset_id}.jpg"), np.full((600, 800, 3), 128, np.uint8))
        conn.execute(
            """INSERT INTO faces (id, asset_id, person_id, x1, y1, x2, y2, source_type)
               VALUES (?, ?, 'p-alice', 1000, 1000, 1800, 1800, 'machine-learning')""",
            (f"f-{asset_id}", asset_id),
        )
        conn.execute(
            """INSERT INTO poses (face_id, method, method_version, status,
                                  yaw, pitch, computed_at)
               VALUES (?, ?, ?, 'ok', ?, 0.0, 'x')""",
            (f"f-{asset_id}", METHOD, VERSION, yaw),
        )
    conn.commit()
    conn.close()

    counts = run_render(cfg, "Alice", client=_StubClient(), landmarker=_RenderLandmarker())
    assert counts["track"] == "sweep"
    assert counts["frames"] == 3
    assert counts["winners"] == ["a1", "a2", "a3"]  # a4 never qualifies

    manifest_path = next((tmp_path / "out" / "Alice").glob("*/manifest.csv"))
    rows = list(csv.DictReader(manifest_path.open(encoding="utf-8")))
    assert [r["target_yaw"] for r in rows] == ["-30.0", "0.0", "30.0"]  # the pan
