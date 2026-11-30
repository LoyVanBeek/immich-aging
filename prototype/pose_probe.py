"""Throwaway pose-sanity probe (WF-3): FaceLandmarker yaw/pitch on real previews.

Picks one face per year (spread across the person's timeline), crops the
recorded bbox out of the local preview, runs FaceLandmarker in IMAGE mode with
`output_facial_transformation_matrixes=True`, and writes overlay images with
the estimated yaw/pitch/roll burned in — for a human to eyeball.

Not part of the package; lives in prototype/. Outputs in prototype/out/.
"""
from __future__ import annotations

import argparse
import math
import sqlite3
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

MODEL = "assets/face_landmarker.task"
OUT = Path("prototype/out")


def euler_from_matrix(m) -> tuple[float, float, float]:
    """Yaw/pitch/roll (degrees) from the canonical→observed transform.

    First-cut convention — this probe exists to verify it. Rotation block
    R = m[0:3][0:3]; if the overlays read mirrored/inverted, flip here.
      pitch = -asin(R[2][1]);  yaw = atan2(R[2][0], R[2][2]);  roll = atan2(R[0][1], R[1][1])
    """
    r = [row[:3] for row in m[:3]]
    pitch = -math.asin(max(-1.0, min(1.0, r[2][1]))) * 180.0 / math.pi
    yaw = math.atan2(r[2][0], r[2][2]) * 180.0 / math.pi
    roll = math.atan2(r[0][1], r[1][1]) * 180.0 / math.pi
    return yaw, pitch, roll


def pick_samples(conn: sqlite3.Connection, person_id: str, limit: int) -> list:
    rows = conn.execute(
        """
        SELECT a.id, a.local_date_time, a.file_created_at,
               f.x1, f.y1, f.x2, f.y2, a.image_width, a.image_height
        FROM assets a
        JOIN faces f ON f.asset_id = a.id AND f.person_id = ?
        WHERE a.missing_at IS NULL AND (f.x2 - f.x1) >= 200 AND (f.y2 - f.y1) >= 200
        ORDER BY COALESCE(a.local_date_time, a.file_created_at)
        """,
        (person_id,),
    ).fetchall()
    picked, seen = [], set()
    for row in rows:
        date = row["local_date_time"] or row["file_created_at"] or ""
        key = date[:7]  # one per month: pose variety beats year coverage here
        if not key or key in seen:
            continue
        seen.add(key)
        picked.append(row)
        if len(picked) >= limit:
            break
    return picked


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("person")
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument("--db", default="immich-aging.db")
    parser.add_argument("--previews", default="previews")
    args = parser.parse_args()

    conn = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    person = conn.execute(
        "SELECT id FROM persons WHERE name = ?", (args.person,)
    ).fetchone()
    if person is None:
        raise SystemExit(f"person {args.person!r} not in the Database")
    samples = pick_samples(conn, person["id"], args.limit)
    print(f"{len(samples)} samples (one per year) for {args.person}")

    options = vision.FaceLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=MODEL),
        running_mode=vision.RunningMode.IMAGE,
        num_faces=5,
        output_facial_transformation_matrixes=True,
    )
    landmarker = vision.FaceLandmarker.create_from_options(options)
    OUT.mkdir(parents=True, exist_ok=True)

    print(f"{'date':<12} {'yaw':>7} {'pitch':>7} {'roll':>7}  file")
    for index, row in enumerate(samples, start=1):
        preview = Path(args.previews) / f"{row['id']}.jpg"
        image = cv2.imread(str(preview))
        if image is None:
            print(f"{row['id'][:8]}: preview unreadable, skipping")
            continue
        scale = image.shape[1] / row["image_width"]
        cx1, cy1 = int(row["x1"] * scale), int(row["y1"] * scale)
        cx2, cy2 = int(row["x2"] * scale), int(row["y2"] * scale)
        mx = int((cx2 - cx1) * 0.6)
        my = int((cy2 - cy1) * 0.6)
        h, w = image.shape[:2]
        box = (max(0, cx1 - mx), max(0, cy1 - my), min(w, cx2 + mx), min(h, cy2 + my))
        crop = image[box[1]:box[3], box[0]:box[2]]

        # tiny faces can't be landmarked at preview scale — upscale cubic
        if crop.shape[1] < 256:
            factor = min(4.0, 256 / crop.shape[1])
            crop = cv2.resize(crop, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)

        rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
        result = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))

        date = (row["local_date_time"] or row["file_created_at"] or "?")[:10]
        label = f"{index:02d}_{date}_{row['id'][:8]}.jpg"
        if not result.face_landmarks:
            cv2.putText(crop, "NO FACE DETECTED", (10, 40),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 255), 2)
            cv2.imwrite(str(OUT / label), crop)
            print(f"{date:<12} {'-':>7} {'-':>7} {'-':>7}  {label} (no face)")
            continue

        # pick the face that covers the most of the crop (the subject's face)
        def spread(landmarks):
            xs = [lm.x for lm in landmarks]
            ys = [lm.y for lm in landmarks]
            return (max(xs) - min(xs)) + (max(ys) - min(ys))

        idx = max(range(len(result.face_landmarks)), key=lambda i: spread(result.face_landmarks[i]))
        landmarks = result.face_landmarks[idx]
        yaw, pitch, roll = euler_from_matrix(result.facial_transformation_matrixes[idx])

        ch, cw = crop.shape[:2]
        for lm in landmarks:
            px, py = int(lm.x * cw), int(lm.y * ch)
            cv2.circle(crop, (px, py), 1, (0, 255, 255), -1)
        nose = landmarks[1]
        cv2.circle(crop, (int(nose.x * cw), int(nose.y * ch)), 4, (0, 0, 255), -1)

        lines = [
            f"{date}",
            f"yaw   {yaw:6.1f}",
            f"pitch {pitch:6.1f}",
            f"roll  {roll:6.1f}",
        ]
        for i, line in enumerate(lines):
            cv2.putText(crop, line, (10, 32 + 30 * i),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 3)
            cv2.putText(crop, line, (10, 32 + 30 * i),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 0, 0), 1)
        cv2.imwrite(str(OUT / label), crop)
        print(f"{date:<12} {yaw:7.1f} {pitch:7.1f} {roll:7.1f}  {label}")


if __name__ == "__main__":
    main()
