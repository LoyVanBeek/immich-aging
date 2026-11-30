"""Pose: FaceLandmarker yaw/pitch for the target Person's faces → Database rows.

WF-3's learned constraints are honored: faces with a bbox under 200px (original
dims) get `status='too_small'` without inference; borderline crops are upscaled
≤4× before landmarking; Immich false positives get `status='no_face'`; `ok`
rows carry yaw/pitch in degrees. Rows are keyed (face, method, method_version):
a pose run fills only missing rows for the pinned pair (incremental, like
Scan); `--re-pose` replaces the pinned pair's rows and never touches other
methods' history. Unreadable previews are skipped entirely (no row) and
counted — they'd succeed on a re-run once the preview is re-downloaded.
"""
from __future__ import annotations

import math
import time
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

from . import db
from .config import Config

MODEL = Path("assets/face_landmarker.task")
_BATCH = 250


def euler_from_matrix(m) -> tuple[float, float]:
    """(yaw, pitch) in degrees — convention verified in WF-3's eyeball test.

    pitch = -asin(R[2][1]); yaw = atan2(R[2][0], R[2][2]) on the rotation block
    of the canonical→observed transform. Down = negative pitch.
    """
    r = [row[:3] for row in m[:3]]
    pitch = -math.asin(max(-1.0, min(1.0, r[2][1]))) * 180.0 / math.pi
    yaw = math.atan2(r[2][0], r[2][2]) * 180.0 / math.pi
    return yaw, pitch


def create_landmarker() -> vision.FaceLandmarker:
    if not MODEL.exists():
        raise SystemExit(
            f"model bundle missing: {MODEL} — vendor assets/face_landmarker.task "
            "(see wayfinder WF-2)"
        )
    options = vision.FaceLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(MODEL)),
        running_mode=vision.RunningMode.IMAGE,
        num_faces=5,
        output_facial_transformation_matrixes=True,
    )
    return vision.FaceLandmarker.create_from_options(options)


def _spread(landmarks) -> float:
    xs = [lm.x for lm in landmarks]
    ys = [lm.y for lm in landmarks]
    return (max(xs) - min(xs)) + (max(ys) - min(ys))


def _face_center(landmarks) -> tuple[float, float]:
    xs = [lm.x for lm in landmarks]
    ys = [lm.y for lm in landmarks]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def detect_face(crop_bgr, landmarker, target: tuple[float, float] | None = None):
    """(landmarks, yaw, pitch) for the face nearest `target` (normalized crop
    coords — the recorded bbox center), or the largest face when target is
    None. None when nothing landmarkable/degenerate. Shared by pose + render:
    picking by recorded-box center keeps neighboring faces out of frames."""
    if crop_bgr is None or crop_bgr.size == 0:
        return None
    rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)
    result = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
    if not result.face_landmarks or not result.facial_transformation_matrixes:
        return None
    faces = result.face_landmarks
    if target is None:
        index = max(range(len(faces)), key=lambda i: _spread(faces[i]))
    else:
        index = min(
            range(len(faces)),
            key=lambda i: math.hypot(_face_center(faces[i])[0] - target[0],
                                     _face_center(faces[i])[1] - target[1]),
        )
    yaw, pitch = euler_from_matrix(result.facial_transformation_matrixes[index])
    if abs(yaw) > 90.0 or abs(pitch) > 90.0:  # degenerate matrix → not a face
        return None
    return faces[index], yaw, pitch


def _crop_face(image, face):
    """(crop, box): the recorded bbox with margin, in the image's coords."""
    scale = image.shape[1] / face["image_width"]
    cx1, cy1 = int(face["x1"] * scale), int(face["y1"] * scale)
    cx2, cy2 = int(face["x2"] * scale), int(face["y2"] * scale)
    mx, my = int((cx2 - cx1) * 0.6), int((cy2 - cy1) * 0.6)
    height, width = image.shape[:2]
    box = (max(0, cx1 - mx), max(0, cy1 - my), min(width, cx2 + mx), min(height, cy2 + my))
    crop = image[box[1]:box[3], box[0]:box[2]]
    if crop.size == 0:  # bbox outside the image (bad ML data) → nothing to landmark
        return None, box
    if crop.shape[1] < 256:
        factor = min(4.0, 256 / max(1, crop.shape[1]))
        crop = cv2.resize(crop, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)
    return crop, box


def _target_norm(face, image, box) -> tuple[float, float] | None:
    """The recorded bbox center, normalized within the crop — the selection
    target that keeps alignment pinned to the subject's face."""
    width, height = box[2] - box[0], box[3] - box[1]
    if width <= 0 or height <= 0:
        return None
    sx = image.shape[1] / face["image_width"]
    sy = image.shape[0] / face["image_height"]
    fcx = (face["x1"] + face["x2"]) / 2 * sx
    fcy = (face["y1"] + face["y2"]) / 2 * sy
    return ((fcx - box[0]) / width, (fcy - box[1]) / height)


def run_pose(
    cfg: Config,
    person_name: str,
    re_pose: bool = False,
    landmarker=None,
) -> dict:
    """Threshold note: `pose.min_bbox_px` is part of the method's semantics —
    changing it requires bumping `pose.method_version` so already-'too_small'
    rows get re-judged (they count as done for the pinned pair otherwise)."""
    conn = db.connect(cfg.db_path)
    try:
        person = conn.execute(
            "SELECT id, name FROM persons WHERE name = ?", (person_name,)
        ).fetchone()
        if person is None:
            raise SystemExit(
                f"person {person_name!r} not in the Database — run `scan {person_name}` first"
            )
        person_id = person["id"]
        method, version = cfg.pose_method, cfg.pose_method_version

        faces = conn.execute(
            """
            SELECT f.id, f.x1, f.y1, f.x2, f.y2,
                   a.image_width, a.image_height, a.preview_path
            FROM faces f JOIN assets a ON a.id = f.asset_id
            WHERE f.person_id = ? AND a.missing_at IS NULL
              AND a.preview_path IS NOT NULL AND f.gone_at IS NULL
              AND a.image_width IS NOT NULL AND a.image_height IS NOT NULL
            ORDER BY a.file_created_at
            """,
            (person_id,),
        ).fetchall()

        done: set[str] = set()
        if not re_pose:
            done = {
                row["face_id"]
                for row in conn.execute(
                    """SELECT face_id FROM poses
                       WHERE method = ? AND method_version = ?""",
                    (method, version),
                )
            }
        todo = [f for f in faces if f["id"] not in done]
        counts = {
            "person": f"{person['name'] or person_name}",
            "faces": len(faces),
            "already_posed": len(faces) - len(todo),
            "ok": 0,
            "no_face": 0,
            "too_small": 0,
            "skipped_unreadable": 0,
        }
        if not todo:
            counts["elapsed_s"] = 0.0
            return counts

        own = landmarker if landmarker is not None else create_landmarker()
        started = time.monotonic()
        batch: list[tuple] = []

        def flush() -> None:
            if not batch:
                return
            if re_pose:
                conn.executemany(
                    """
                    INSERT INTO poses (face_id, method, method_version, status,
                                       yaw, pitch, computed_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(face_id, method, method_version) DO UPDATE SET
                        status = excluded.status,
                        yaw = excluded.yaw,
                        pitch = excluded.pitch,
                        computed_at = excluded.computed_at
                    """,
                    batch,
                )
            else:
                conn.executemany(
                    """
                    INSERT OR IGNORE INTO poses (face_id, method, method_version,
                                                 status, yaw, pitch, computed_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    batch,
                )
            conn.commit()
            batch.clear()

        try:
            for index, face in enumerate(todo, start=1):
                box_w, box_h = face["x2"] - face["x1"], face["y2"] - face["y1"]
                if box_w < cfg.pose_min_bbox_px or box_h < cfg.pose_min_bbox_px:
                    status, angles = "too_small", None
                else:
                    image = cv2.imread(face["preview_path"])
                    if image is None:
                        counts["skipped_unreadable"] += 1
                        continue
                    crop, box = _crop_face(image, face)
                    if crop is None:  # degenerate bbox → recorded as spurious
                        status, angles = "no_face", None
                    else:
                        target = _target_norm(face, image, box)
                        found = detect_face(crop, own, target)
                        angles = None if found is None else (found[1], found[2])
                        status = "ok" if angles is not None else "no_face"
                batch.append(
                    (
                        face["id"], method, version, status,
                        None if angles is None else round(angles[0], 2),
                        None if angles is None else round(angles[1], 2),
                        db.utcnow(),
                    )
                )
                counts[status] += 1
                if len(batch) >= _BATCH:
                    flush()
                    rate = index / max(time.monotonic() - started, 1e-6)
                    eta_min = (len(todo) - index) / max(rate, 1e-6) / 60
                    print(
                        f"posed {index}/{len(todo)} ({100 * index // len(todo)}%) "
                        f"ok={counts['ok']} eta≈{eta_min:.0f}m",
                        flush=True,
                    )
            flush()
        finally:
            if landmarker is None:
                try:
                    own.close()
                except Exception:
                    pass
        counts["elapsed_s"] = round(time.monotonic() - started, 1)
        return counts
    finally:
        conn.close()
