---
id: map
title: immich-aging — from Immich photos to an aging animation
labels: [wayfinder:map]
status: closed
---

## Destination

The `immich-aging` CLI exists in this repo and has produced a first real animation from the user's Immich server: chronologically ordered, pose-consistent, aligned face crops as numbered frames (+ optional MP4), backed by `immich-aging.db`, the durable image→pose database.

## Notes

- Domain: self-hosted Immich v3.x; tool is Python ≥3.11, uv-managed, runs on the user's Linux machine over HTTP with `x-api-key`. Canonical design: [docs/design.md](../docs/design.md).
- **Execution is carried inside this map** (destination override): build work is `wayfinder:task` tickets, not a separate effort.
- Skills per ticket type: `grilling` + `domain-modeling` for HITL; `research` (via subagent) for research; `prototype` for the pose-sanity ticket.
- Server reachable from this machine; API key available. Thousands of photos for the target Person and one `GET /faces` call per asset — the Database is mandatory, not optional.
- One Person per run; archived photos included, trashed/locked excluded; one Frame per Time bucket, empty buckets skipped.
- Config: TOML + CLI overrides — Spread knob (degrees), bucket size, frame size, fps, track mode, sweep start/end yaw, output dir.
- Accepted limitations: detector misses invisible; gap years skipped; Pose is "roughly" grade.
- Tracker: local markdown. Claim = set `assignee` in the ticket's frontmatter before working it. Close = `status: closed` + a `## Resolution` section + one line added to Decisions so far. **Git hygiene: end every session with HEAD on `main`** — a restart can strand whatever branch HEAD was parked on (this exact race cost a merge on 2026-11-30); throwaway research branches are for commits, never for parking.

## Decisions so far

- [Immich API facts — what the server gives vs what the tool computes](tickets/WF-1-immich-api-facts.md): `POST /search/metadata` (personIds, cursor pages), `GET /faces` (bbox only — no landmarks/pose/score), `fileCreatedAt` for ordering, originals vs previews, `x-api-key` + required scopes; Pose and crops are the tool's own job.
- [Is MediaPipe FaceMesh the right pose dependency in 2026?](tickets/WF-2-mediapipe-currency.md): keep MediaPipe, switch to Tasks **FaceLandmarker** (`mediapipe >= 1.2.3`) — first-class pose matrix, no PnP; legacy FaceMesh is gone from 1.x wheels; dlib stays plan-B (its landmark model is non-commercial). Findings: [research-notes/mediapipe-currency.md](../research-notes/mediapipe-currency.md).
- [API key + server URL recorded and verified](tickets/WF-4-api-key-setup.md): key verified live on server v3.3.5 at `http://immich.example:2283`; scan-critical endpoints proven; two dialect fixes folded into the client (visibility-as-object, cursor under `assets`).
- [Database schema — durable, incremental, all-faces](tickets/WF-5-database-schema.md): pose history per method+version, soft-state missing assets, previews as files, versioned migrations, pose for the target person only; render runs **not** recorded (owner's call) — spec in [docs/db-schema.md](../docs/db-schema.md).
- [Does FaceLandmarker yaw/pitch pass the eyeball test on real photos?](tickets/WF-3-pose-sanity-prototype.md): **passes** — convention locked, min-bbox 200px + upscale folded into WF-7; ~50% of Immich bboxes on Alice's early data are spurious → flagged in the Database (schema v2, `poses.status`).
- [Scaffold + Scan — project skeleton and the expensive run](tickets/WF-6-scaffold-and-scan.md): done and proven on real data — Alice scanned (9,496 assets, 21,142 faces, ~4 GB previews, 2005→2026) and re-scanned clean (100.9s, all skips).
- [Pose into the Database — FaceLandmarker → yaw/pitch rows](tickets/WF-7-pose-into-database.md): `pose` command live; Alice swept in 77.7s — 463 ok faces covering 73 months of 2020–2026, false positives recorded as `no_face`, 73% too_small at the (now configurable) 200px threshold; pre-birth tail flagged for Render's birthDate sanity rule.
- [Render (constant) — clusters, Coverage, buckets, aligned frames](tickets/WF-8-render-constant.md): `render` live — **all four videos rendered weekly** (Alice 165 frames/2,343 poses · Bob 105/1,884 · Carol 63/635 · Loy 132/937), sharp originals, correct faces; post-closure fixes: bbox-basis root cause (ML runs downscaled — EXIF dims never a fallback), nearest-recorded-face selection, EXIF orientation on originals, `--refresh`/`--refresh-asset` for label corrections.
- [First real animation — Scan + Render + human verdict](tickets/WF-10-first-animation.md): **owner verdict received — "These agree good!"** on all four weekly renders; Destination met.
- [Render (sweep) — the left-to-right pan across the years](tickets/WF-9-sweep-mode.md): `--track sweep` live — per-bucket yaw targets pan start→end, empty buckets skipped; sweep renders delivered for all four (Alice 183 frames · Bob 122 · Carol 77 · Loy 110), `target_yaw` in every manifest.

**Destination reached 2026-12-01** — every ticket closed; the tool is in daily use by its owner. New wishes (poses for other persons' analytics, distribution beyond `uv run`, GIF/morph polish) start a fresh effort.

## Not yet specified

- Analytics/plots and multi-person queries over the Database (the owner's stated "later") — sharpens once the schema and first animation exist.
- Cluster-algorithm choice is settled into WF-8's contract (greedy on yaw/pitch within the Spread knob; the pose-sanity prototype confirmed the accuracy it needs).
- Edge-case policy (missing-EXIF ordering fallbacks, detector misses, poor-coverage warnings) — sharpens during build.
- Distribution beyond `uv run` (pipx etc.) — post-v1.

## Out of scope

- Web UI / sliders preview — declined; CLI + config instead.
- Contact-sheet artifact — declined; verify by watching frames/MP4.
- Morphing/crossfade animation — out; MP4 is a plain sequence, fancy cuts happen in the owner's own tool.
- Writing anything back to Immich — the tool is strictly read-only against the server.
- Multi-person mode in v1 — one Person per run.
