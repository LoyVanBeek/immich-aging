---
id: WF-8
title: Render (constant) — clusters, Coverage, buckets, aligned frames
labels: [wayfinder:task]
status: open
assignee: agent
blocked-by: [WF-7]
parent: ../map.md
---

## Question

What must exist for constant-track rendering to be done? Offline from the Database: cluster Faces on yaw/pitch within the Spread knob → auto-pick the cluster with best Coverage (`--list-clusters` shows all with counts and date ranges; `--cluster N` overrides) → Time buckets (default 1 month, EXIF local time, `fileCreatedAt` ordering, empty skipped) → Winner per bucket = qualifying Face closest to the cluster center → chronological sanity: when Immich knows the Person's `birthDate`, faces dated before it are excluded (logged count — Alice's cluster contains pre-birth 2005–2019 assets) → download originals for Winners only → align (eyes level, fixed scale, square crop, frame size default 512) → numbered `0001.jpg…` frames in a per-render output folder → final video named `<Person>.mp4` in that folder (owner wants e.g. `Alice.mp4`, `Bob.mp4`, `Carol.mp4`, `Loy.mp4`) → optional GIF via ffmpeg when present (fps default 6).
