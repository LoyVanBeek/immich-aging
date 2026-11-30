# immich-aging — design v2 (confirmed 2026-11-30)

The settled design from the charting grill. Every build ticket implements a slice of this; changes go through the wayfinder map.

## Destination

A small Python CLI that turns one Person's Immich photos into a chronologically ordered, pose-consistent, aligned face-crop animation — frames (+ optional MP4) backed by a durable image→pose database.

## Pipeline

- **Scan** (expensive, once, then incremental): resolve Person by name → `POST /search/metadata` (personIds filter, archived included, trashed/locked excluded, ordered by `fileCreatedAt` asc, cursor pagination) → `GET /faces` per asset → preview thumbnails → FaceLandmarker → yaw/pitch from its pose matrix → everything into `immich-aging.db`.
- **Render** (offline, seconds): cluster on yaw/pitch within the Spread knob → auto-pick best-Coverage cluster (`--list-clusters` / `--cluster N` override) → Time buckets (day-span, default 30 days, EXIF local time, empty skipped) → Winner per bucket (closest to that bucket's Pose target) → download originals for Winners only → aligned square crops (eyes level, fixed scale, frame size default 512) → numbered `0001.jpg…` frames in a per-render output folder → optional MP4/GIF via ffmpeg when present (fps default 12).
- **Pose tracks**: **constant** (default — auto-cluster) | **sweep** (yaw pans start→end across the span; pitch stays natural per era).

## Database

`immich-aging.db`: durable, incremental; stores every face of every scanned asset with its person assignment, asset metadata, pose rows (method + version), and scan bookkeeping. Documented and SQL-queryable; the agreed future uses (analytics, multi-person queries) are planned to need no re-scan.

## Decisions log (abridged)

- Runnable tool, CLI + TOML config; uv + pyproject; Python ≥3.11.
- Auto Pose clusters over anchor-photo selection; Spread knob in degrees.
- Buckets skip empty; one Frame per bucket.
- Scan on previews; originals only for Winners.
- SQLite durable + incremental; all faces stored.
- Archived photos included; trashed/locked excluded; one Person per run.
- MediaPipe Tasks FaceLandmarker (`mediapipe >= 1.2.3`) — pose read from `facial_transformation_matrixes`, no PnP; model bundle vendored (Apache-2.0). dlib is the documented plan-B (its landmark model is non-commercial).
- Frames + MP4 only — no contact sheet, no web UI.

## Accepted limitations

Faces Immich's detector missed are invisible; gap years are skipped; pose accuracy is "roughly" grade.
