"""Render: Database → pose-consistent chronological aligned frames + <Person>.mp4.

Constant track (WF-8): cluster the Person's ok-pose Faces on yaw/pitch within
the Spread knob, auto-pick the cluster with best Coverage (`--cluster N`
overrides), bucket by month (EXIF local time, empty skipped), Winner per
bucket = member closest to the cluster center, chronological sanity via the
Person's birthDate, aligned square crop (iris-anchored affine; original pixels
with preview fallback), numbered frames, MP4 via ffmpeg when available.
"""
from __future__ import annotations

import base64
import csv
import html
import math
import shutil
import subprocess
import time
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

import cv2
import numpy as np

from . import db
from .config import Config
from .immich import ImmichClient
from .pose import _spread, _target_norm, create_landmarker, detect_face, detect_face

EYE_TARGET_FRAC = 0.40   # interocular distance as a fraction of the frame
EYE_HEIGHT_FRAC = 0.42   # eye-line height in the frame
IRIS_RIGHT = (468, 469, 470, 471, 472)
IRIS_LEFT = (473, 474, 475, 476, 477)
_ORIGINALS = Path("originals")
_permission_warned: set[str] = set()


# -- selection ---------------------------------------------------------------

def _person_faces(cfg: Config, person_name: str):
    conn = db.connect(cfg.db_path)
    try:
        person = conn.execute(
            "SELECT id, name, birth_date FROM persons WHERE name = ?", (person_name,)
        ).fetchone()
        if person is None:
            raise SystemExit(
                f"person {person_name!r} not in the Database — run `scan {person_name}` first"
            )
        faces = _load_faces(conn, person["id"], cfg.pose_method,
                            cfg.pose_method_version, person["birth_date"])
    finally:
        conn.close()
    if not faces:
        raise SystemExit(
            f"no ok pose rows for {person_name!r} — run `pose {person_name}` first"
        )
    return person, faces


def list_clusters(cfg: Config, person_name: str) -> None:
    _, faces = _person_faces(cfg, person_name)
    print_clusters(_cluster(faces, cfg.max_spread_deg))


def _load_faces(conn, person_id: str, method: str, version: str, birth_date: str | None):
    rows = conn.execute(
        """
        SELECT f.id, f.asset_id, f.x1, f.y1, f.x2, f.y2,
               a.image_width, a.image_height, a.preview_path,
               a.local_date_time, a.file_created_at,
               p.yaw, p.pitch
        FROM poses p
        JOIN faces f ON f.id = p.face_id
        JOIN assets a ON a.id = f.asset_id
        WHERE p.method = ? AND p.method_version = ? AND p.status = 'ok'
          AND f.person_id = ? AND a.missing_at IS NULL
          AND a.preview_path IS NOT NULL AND f.gone_at IS NULL
          AND a.image_width IS NOT NULL AND a.image_height IS NOT NULL
        ORDER BY COALESCE(a.local_date_time, a.file_created_at)
        """,
        (method, version, person_id),
    ).fetchall()
    faces = []
    for row in rows:
        date = row["local_date_time"] or row["file_created_at"] or ""
        if birth_date and date[:10] < birth_date:  # chronological sanity (WF-8)
            continue
        faces.append(dict(row) | {"date": date})
    return faces


def _cluster(faces: list[dict], max_spread_deg: float) -> list[dict]:
    """Greedy, date-ordered, deterministic: join the nearest center within spread."""
    clusters: list[dict] = []
    for face in faces:
        best, best_dist = None, None
        for cluster in clusters:
            n = len(cluster["faces"])
            cy, cp = cluster["sy"] / n, cluster["sp"] / n
            dist = math.hypot(face["yaw"] - cy, face["pitch"] - cp)
            if dist <= max_spread_deg and (best is None or dist < best_dist):
                best, best_dist = cluster, dist
        if best is None:
            best = {"faces": [], "sy": 0.0, "sp": 0.0}
            clusters.append(best)
        best["faces"].append(face)
        best["sy"] += face["yaw"]
        best["sp"] += face["pitch"]
    for cluster in clusters:
        n = max(1, len(cluster["faces"]))
        cluster["center"] = (cluster["sy"] / n, cluster["sp"] / n)
        cluster["months"] = sorted({f["date"][:7] for f in cluster["faces"]})
    clusters.sort(key=lambda c: (-len(c["months"]), -len(c["faces"])))
    return clusters


def print_clusters(clusters: list[dict]) -> None:
    print(f"{len(clusters)} pose clusters (spread knob applied); best coverage first:")
    for i, cluster in enumerate(clusters, start=1):
        cy, cp = cluster["center"]
        months = cluster["months"]
        span = f"{months[0]}..{months[-1]}" if months else "-"
        print(
            f"  #{i}: {len(cluster['faces']):4d} faces, {len(months):3d} months ({span}), "
            f"center yaw {cy:6.1f} pitch {cp:6.1f}"
        )


def _winners(cluster: dict, bucket_days: int) -> list[tuple[str, list[dict], float]]:
    """Per bucket: members sorted by pose distance (then date) to the cluster
    center; the third element is the bucket's Pose-target yaw (constant = center)."""
    buckets = _bucket_faces(cluster["faces"], bucket_days)
    cy, cp = cluster["center"]
    return [
        (start,
         sorted(members,
                key=lambda f: (math.hypot(f["yaw"] - cy, f["pitch"] - cp), f["date"], f["id"])),
         cy)
        for start, members in buckets
    ]


def _bucket_faces(faces: list[dict], bucket_days: int) -> list[tuple[str, list[dict]]]:
    """Day-span buckets aligned from the earliest date, chronological."""
    by_day = defaultdict(list)
    for face in faces:
        by_day[face["date"][:10]].append(face)
    days_sorted = sorted(by_day)
    step = max(1, bucket_days)
    base = date.fromisoformat(days_sorted[0]).toordinal()
    buckets = defaultdict(list)
    for day in days_sorted:
        ordinal = date.fromisoformat(day).toordinal()
        buckets[date.fromordinal(base + ((ordinal - base) // step) * step).isoformat()].extend(
            by_day[day]
        )
    return [(start, buckets[start]) for start in sorted(buckets)]


def _sweep_winners(
    buckets: list[tuple[str, list[dict]]],
    start_yaw: float,
    end_yaw: float,
    pitch_target: float,
    max_spread_deg: float,
) -> list[tuple[str, list[dict], float]]:
    """Per bucket: the Pose target's yaw interpolates linearly from start_yaw
    (oldest bucket) to end_yaw (newest); members beyond the Spread knob don't
    qualify; buckets with no qualifying face are skipped by the caller."""
    first = date.fromisoformat(buckets[0][0]).toordinal()
    last = date.fromisoformat(buckets[-1][0]).toordinal()
    span = max(1, last - first)
    winners = []
    for start, members in buckets:
        t = (date.fromisoformat(start).toordinal() - first) / span
        target_yaw = start_yaw + t * (end_yaw - start_yaw)
        candidates = sorted(
            (f for f in members
             if math.hypot(f["yaw"] - target_yaw, f["pitch"] - pitch_target) <= max_spread_deg),
            key=lambda f: (math.hypot(f["yaw"] - target_yaw, f["pitch"] - pitch_target),
                           f["date"], f["id"]),
        )
        if candidates:  # buckets with no qualifying face are skipped (WF-9)
            winners.append((start, candidates, target_yaw))
    return winners


# -- alignment ---------------------------------------------------------------

def _centroid(landmarks, indices) -> tuple[float, float]:
    xs = [landmarks[i].x for i in indices]
    ys = [landmarks[i].y for i in indices]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def _eye_points(landmarks):
    if len(landmarks) >= 478:
        rx, ry = _centroid(landmarks, IRIS_RIGHT)
        lx, ly = _centroid(landmarks, IRIS_LEFT)
    else:  # legacy 468 mesh: eye corners as anchors
        rx, ry = _centroid(landmarks, (33, 133))
        lx, ly = _centroid(landmarks, (362, 263))
    if lx > rx:  # image-left eye first, always
        (lx, ly), (rx, ry) = (rx, ry), (lx, ly)
    return (lx, ly), (rx, ry)


def _eye_affine(eye_l, eye_r, frame_size: int):
    """Affine that levels the eye line, scales it to EYE_TARGET_FRAC, and puts
    the eye midpoint at (frame center x, EYE_HEIGHT_FRAC y)."""
    dx, dy = eye_r[0] - eye_l[0], eye_r[1] - eye_l[1]
    angle = math.degrees(math.atan2(dy, dx))
    dist = math.hypot(dx, dy) or 1.0
    scale = (EYE_TARGET_FRAC * frame_size) / dist
    cx, cy = (eye_l[0] + eye_r[0]) / 2, (eye_l[1] + eye_r[1]) / 2
    m = cv2.getRotationMatrix2D((cx, cy), angle, scale)
    dst_x, dst_y = frame_size / 2, EYE_HEIGHT_FRAC * frame_size
    # SET the translation (the matrix already center-rotates; += would
    # double-count it) so the eye midpoint lands exactly on the target.
    m[0, 2] = dst_x - (m[0, 0] * cx + m[0, 1] * cy)
    m[1, 2] = dst_y - (m[1, 0] * cx + m[1, 1] * cy)
    return m


# -- pixels ------------------------------------------------------------------

def _crop_region(image, face, scale: float):
    x1, y1 = int(face["x1"] * scale), int(face["y1"] * scale)
    x2, y2 = int(face["x2"] * scale), int(face["y2"] * scale)
    mx, my = int((x2 - x1) * 0.6), int((y2 - y1) * 0.6)
    height, width = image.shape[:2]
    return (max(0, x1 - mx), max(0, y1 - my), min(width, x2 + mx), min(height, y2 + my))


def _exif_orientation(data: bytes) -> int:
    """EXIF orientation (1–8) of a JPEG; 0 when absent or not a JPEG.
    Minimal scan: APP1 → TIFF IFD0 → tag 0x0112."""
    if data[:2] != b"\xff\xd8":
        return 0
    index = 2
    try:
        while index + 4 < len(data):
            if data[index] != 0xFF:
                return 0
            marker = data[index + 1]
            if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
                index += 2
                continue
            length = int.from_bytes(data[index + 2:index + 4], "big")
            if length < 2:
                return 0
            if marker == 0xE1 and data[index + 4:index + 10] == b"Exif\x00\x00":
                return _tiff_orientation(data[index + 10:index + 2 + length])
            index += 2 + length
    except (IndexError, ValueError):
        return 0
    return 0


def _tiff_orientation(tiff: bytes) -> int:
    if len(tiff) < 8 or tiff[:2] not in (b"II", b"MM"):
        return 0
    byteorder = "little" if tiff[:2] == b"II" else "big"
    if int.from_bytes(tiff[2:4], byteorder) != 42:
        return 0
    offset = int.from_bytes(tiff[4:8], byteorder)
    if offset + 2 > len(tiff):
        return 0
    count = int.from_bytes(tiff[offset:offset + 2], byteorder)
    for i in range(count):
        entry = tiff[offset + 2 + 12 * i:offset + 14 + 12 * i]
        if len(entry) < 12:
            return 0
        if int.from_bytes(entry[0:2], byteorder) == 0x0112:  # Orientation
            return int.from_bytes(entry[8:10], byteorder)
    return 0


def _apply_orientation(image, orientation: int):
    """Apply the EXIF orientation the way Immich's preview pipeline does, so
    bbox coordinates (stored in oriented space) map onto decoded pixels.
    Mapping follows PIL's exif_transpose."""
    if orientation == 2:
        return cv2.flip(image, 1)
    if orientation == 3:
        return cv2.rotate(image, cv2.ROTATE_180)
    if orientation == 4:
        return cv2.flip(image, 0)
    if orientation == 5:
        return cv2.transpose(image)
    if orientation == 6:
        return cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
    if orientation == 7:
        return cv2.flip(cv2.transpose(image), 1)  # anti-transpose
    if orientation == 8:
        return cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return image


def _load_source(face: dict, client: ImmichClient):
    """(image, crop_box) — original first (EXIF-oriented), preview fallback.
    The box is in the returned image's pixel coords; face['image_width'] is
    the bbox basis (Immich stores oriented dimensions)."""
    original_path = _ORIGINALS / f"{face['asset_id']}.bin"
    if not original_path.exists():
        try:
            original_path.write_bytes(client.get_original(face["asset_id"]))
        except Exception as exc:  # network/permission hiccup → preview fallback
            message = str(exc)
            signature = "asset.download" if "asset.download" in message else message[:120]
            if signature not in _permission_warned:
                _permission_warned.add(signature)
                print(f"original download failed for {face['asset_id'][:8]}: {message[:200]}")
    if original_path.exists():
        data = original_path.read_bytes()
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if image is not None:  # imdecode ignores EXIF — apply it ourselves
            image = _apply_orientation(image, _exif_orientation(data))
            return image, _crop_region(image, face, 1.0)
    if face["preview_path"]:
        image = cv2.imread(face["preview_path"])
        if image is not None:
            scale = image.shape[1] / face["image_width"]
            return image, _crop_region(image, face, scale)
    return None, None


def _build_frame(face: dict, client: ImmichClient, landmarker, frame_size: int):
    source, box = _load_source(face, client)
    if source is None:
        return None
    crop = source[box[1]:box[3], box[0]:box[2]]
    if crop.size == 0:
        return None
    found = detect_face(crop, landmarker, _target_norm(face, source, box))
    if found is None:
        return None
    landmarks = found[0]  # the face nearest the recorded bbox — never a neighbor
    eye_l, eye_r = _eye_points(landmarks)
    width, height = box[2] - box[0], box[3] - box[1]
    eye_l = (box[0] + eye_l[0] * width, box[1] + eye_l[1] * height)
    eye_r = (box[0] + eye_r[0] * width, box[1] + eye_r[1] * height)
    affine = _eye_affine(eye_l, eye_r, frame_size)
    return cv2.warpAffine(source, affine, (frame_size, frame_size),
                          flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)


def _unaligned_frame(image, box, frame_size: int):
    """Last-resort frame for buckets where nothing landmarked."""
    crop = image[box[1]:box[3], box[0]:box[2]]
    canvas = np.full((frame_size, frame_size, 3), 128, np.uint8)
    if crop.size == 0:
        return canvas
    height, width = crop.shape[:2]
    factor = frame_size / max(height, width)
    crop = cv2.resize(crop, (max(1, int(width * factor)), max(1, int(height * factor))),
                      interpolation=cv2.INTER_CUBIC)
    ch, cw = crop.shape[:2]
    y0, x0 = (frame_size - ch) // 2, (frame_size - cw) // 2
    canvas[y0:y0 + ch, x0:x0 + cw] = crop
    return canvas


# -- video -------------------------------------------------------------------

def _write_manifest_html(
    path: Path,
    title: str,
    rows: list[tuple[int, str, str, float, float]],
    frames_dir: Path,
    base_url: str,
) -> None:
    """Self-contained contact sheet: frame thumbnails embedded as data URIs,
    each card links to the photo in Immich."""
    cards = []
    for frame_no, asset_id, day, yaw, pitch, target in rows:
        frame_path = frames_dir / f"{frame_no:04d}.jpg"
        b64 = base64.b64encode(frame_path.read_bytes()).decode("ascii")
        url = f"{base_url}/photos/{asset_id}"
        cards.append(
            f'<a class="card" href="{html.escape(url, quote=True)}" target="_blank" rel="noopener">'
            f'<img loading="lazy" src="data:image/jpeg;base64,{b64}" alt="frame {frame_no:04d}">'
            f'<div class="meta"><b>#{frame_no:04d}</b> · {html.escape(day)}<br>'
            f"yaw {yaw:+.1f}° · pitch {pitch:+.1f}° · target {target:+.1f}°<br>"
            "open in Immich →</div></a>"
        )
    span = f"{rows[0][2]} → {rows[-1][2]}" if rows else ""
    document = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title><style>"
        "body{font-family:system-ui,sans-serif;background:#111;color:#eee;margin:24px}"
        "h1{font-size:20px}h1 small{font-weight:400;color:#999}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px}"
        ".card{background:#1c1c1c;border-radius:10px;overflow:hidden;display:block;color:inherit}"
        ".card img{width:100%;display:block}"
        ".meta{padding:8px 10px;font-size:12px;line-height:1.5}"
        "a{color:#7ab8ff}"
        "</style></head><body>"
        f"<h1>{html.escape(title)} "
        f"<small>{html.escape(span)} · {len(rows)} frames · click a card to open it in Immich</small></h1>"
        f"<div class='grid'>{''.join(cards)}</div></body></html>"
    )
    path.write_text(document, encoding="utf-8")


def _make_video(frames_dir: Path, mp4_path: Path, fps: float) -> bool:
    if not shutil.which("ffmpeg"):
        print("ffmpeg not found — frames written; install ffmpeg for the MP4")
        return False
    result = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps),
         "-i", str(frames_dir / "%04d.jpg"),
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(mp4_path)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        print(f"ffmpeg failed: {result.stderr[-300:]}")
        return False
    return True


def _make_gif(frames_dir: Path, gif_path: Path, fps: float) -> bool:
    if not shutil.which("ffmpeg"):
        return False
    result = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps),
         "-i", str(frames_dir / "%04d.jpg"),
         "-vf", "scale=320:-2:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse",
         str(gif_path)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        print(f"gif failed: {result.stderr[-200:]}")
        return False
    return True


# -- entry points ------------------------------------------------------------

def run_render(
    cfg: Config,
    person_name: str,
    cluster_override: int | None = None,
    list_only: bool = False,
    gif: bool = False,
    client: ImmichClient | None = None,
    landmarker=None,
) -> dict:
    person, faces = _person_faces(cfg, person_name)
    if list_only:
        clusters = _cluster(faces, cfg.max_spread_deg)
        print_clusters(clusters)
        return {"clusters": len(clusters)}
    if cfg.track == "sweep":
        if cluster_override:
            raise SystemExit("--cluster applies to constant mode only (sweep has no clusters)")
        buckets = _bucket_faces(faces, cfg.bucket_days)
        pitch_target = sum(f["pitch"] for f in faces) / len(faces)
        winners = _sweep_winners(
            buckets, cfg.sweep_start_yaw, cfg.sweep_end_yaw, pitch_target, cfg.max_spread_deg
        )
        pool_size = len(faces)
        chosen_desc = f"sweep {cfg.sweep_start_yaw:+.0f}°→{cfg.sweep_end_yaw:+.0f}°"
    else:
        clusters = _cluster(faces, cfg.max_spread_deg)
        index = cluster_override or 1
        if not 1 <= index <= len(clusters):
            raise SystemExit(
                f"cluster #{index} out of range — {len(clusters)} clusters (see --list-clusters)"
            )
        chosen = clusters[index - 1]
        winners = _winners(chosen, cfg.bucket_days)
        pool_size = len(chosen["faces"])
        chosen_desc = f"cluster #{index}"
    person_display = person["name"] or person_name
    client = client or ImmichClient(cfg.base_url, cfg.api_key)
    own = landmarker if landmarker is not None else create_landmarker()
    out_dir = Path(cfg.output_dir) / person_display / datetime.now().strftime("%Y%m%d-%H%M%S")
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    written = 0
    used_assets: list[str] = []
    manifest_rows: list[tuple] = []
    try:
        for bucket_start, candidates, target_yaw in winners:
            if not candidates:  # defensive: sweep buckets are pre-filtered
                continue
            frame, chosen_face = None, None
            for candidate in candidates:
                built = _build_frame(candidate, client, own, cfg.frame_size)
                if built is not None:
                    frame, chosen_face = built, candidate
                    break
            if frame is None:
                face = candidates[0]
                source, box = _load_source(face, client)
                if source is not None:
                    frame = _unaligned_frame(source, box, cfg.frame_size)
                    chosen_face = face
            if frame is None or chosen_face is None:
                continue
            written += 1  # sequential file numbering — no gaps, ffmpeg-safe
            cv2.imwrite(str(frames_dir / f"{written:04d}.jpg"), frame,
                        [cv2.IMWRITE_JPEG_QUALITY, 92])
            manifest_rows.append((
                written, chosen_face["asset_id"], chosen_face["date"][:10],
                chosen_face["yaw"], chosen_face["pitch"], round(target_yaw, 1),
            ))
            used_assets.append(chosen_face["asset_id"])
            if written % 10 == 0:
                rate = written / max(time.monotonic() - started, 1e-6)
                print(f"frames {written}/{len(winners)} ({rate:.1f} frames/s)", flush=True)
    finally:
        if landmarker is None:
            try:
                own.close()
            except Exception:
                pass
    video_path = None
    manifest_path = None
    manifest_html = None
    if written:
        manifest_path = out_dir / "manifest.csv"
        with manifest_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["frame", "asset_id", "date", "yaw", "pitch", "target_yaw", "url"])
            for frame_no, asset_id, day, yaw, pitch, target in manifest_rows:
                writer.writerow([frame_no, asset_id, day, yaw, pitch, target,
                                 f"{cfg.base_url}/photos/{asset_id}"])
        manifest_html = out_dir / "manifest.html"
        _write_manifest_html(
            manifest_html,
            f"{person_display} — aging frames",
            manifest_rows,
            frames_dir,
            cfg.base_url,
        )
        mp4 = out_dir / f"{person_display}.mp4"
        if _make_video(frames_dir, mp4, cfg.fps):
            video_path = str(mp4)
        if gif:
            _make_gif(frames_dir, out_dir / f"{person_display}.gif", cfg.fps)
    counts = {
        "person": person_display,
        "track": cfg.track,
        "chosen": chosen_desc,
        "faces_in_pool": pool_size,
        "buckets": len(winners),
        "frames": written,
        "winners": used_assets,
        "video": video_path,
        "manifest": str(manifest_path) if manifest_path else None,
        "manifest_html": str(manifest_html) if manifest_html else None,
        "out_dir": str(out_dir),
        "elapsed_s": round(time.monotonic() - started, 1),
    }
    return counts
