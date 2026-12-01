---
id: WF-8
title: Render (constant) — clusters, Coverage, buckets, aligned frames
labels: [wayfinder:task]
status: closed
assignee: agent
blocked-by: [WF-7]
parent: ../map.md
---

## Question

What must exist for constant-track rendering to be done? Offline from the Database: cluster Faces on yaw/pitch within the Spread knob → auto-pick the cluster with best Coverage (`--list-clusters` shows all with counts and date ranges; `--cluster N` overrides) → Time buckets (default 1 month, EXIF local time, `fileCreatedAt` ordering, empty skipped) → Winner per bucket = qualifying Face closest to the cluster center → chronological sanity: when Immich knows the Person's `birthDate`, faces dated before it are excluded (logged count — Alice's cluster contains pre-birth 2005–2019 assets) → download originals for Winners only → align (eyes level, fixed scale, square crop, frame size default 512) → numbered `0001.jpg…` frames in a per-render output folder → final video named `<Person>.mp4` in that folder (owner wants e.g. `Alice.mp4`, `Bob.mp4`, `Carol.mp4`, `Loy.mp4`) → optional GIF via ffmpeg when present (fps default 6).

## Resolution

Resolved 2026-11-30. Build: `render <person>` (+ `--list-clusters`, `--cluster N`, `--gif`), greedy date-ordered clustering, coverage auto-pick, monthly buckets, iris-anchored alignment (478-landmark iris centroids → level+scale affine; verified numerically in tests), originals with preview fallback, `originals/` cache, `<Person>.mp4` via ffmpeg, frames `0001.jpg…` in `output/<Person>/<runstamp>/frames/`. Schema v3 added `persons.birth_date` (Scan captures it; `run` = scan → pose → render). 6 tests passing (affine math pinned, cluster/bucket/winner selection, frame geometry).

**Real run (Alice, cluster #1):** 82 faces → **45 monthly frames (2020-09 → 2026-11) + `Alice.mp4` in 4.5s**. Alignment verified visually: frame 1 baby, frame 45 six-year-old, both level and centered. Caveat: the API key lacks `asset.download`, so **all frames came from the preview fallback** (sharper originals are one re-render away once the key carries the scope); 403 noise deduplicated in logs. Cluster survey: 23 clusters, #1 = near-frontal (yaw −5.5°, pitch −1.5°).

**Post-closure fixes (2026-11-30 → 12-01), all verified on real data:**
1. **Wrong-face frames** (owner report): selection picked the *largest* face in the margin crop — now picks the face **nearest the recorded bbox center** (shared `detect_face`).
2. **EXIF orientation**: `cv2.imdecode` ignores it; originals are now oriented before bbox mapping (minimal EXIF parser + PIL-equivalent transforms).
3. **The mislabel root cause**: EXIF-dims fallback was the wrong bbox basis — Immich's ML runs on downscaled images (e.g. 2880×1440 for a 4608px original) and reports *that* basis. Removed; assets without payload dims stay NULL and are skipped until a refresh.
4. **Label corrections don't bump asset `updatedAt`** → `scan --refresh` / `--refresh-asset <id>` force face refetches; the tight loop is: manifest URL → fix in Immich → `scan <person> --refresh-asset <id>` → re-render.
5. Final normalized state: weekly renders for all four people — Alice 165 frames (2,343 ok poses), Bob 105 (1,884), Carol 63 (635), Loy 132 (937); zero NULL-dim faces; originals sharp.
