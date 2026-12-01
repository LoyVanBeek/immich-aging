---
id: WF-9
title: Render (sweep) — the left-to-right pan across the years
labels: [wayfinder:task]
status: closed
assignee: agent
blocked-by: [WF-8]
parent: ../map.md
---

## Question

What must exist for sweep rendering to be done? Per-bucket Pose target interpolated linearly from a start yaw to an end yaw across the whole span (config keys; pitch untouched); same Winner rule (closest to that bucket's target within the Spread knob, empty buckets skipped); constant remains the default mode.

## Resolution

Resolved 2026-12-01. `render <person> --track sweep`: the pool is **all** the Person's ok-pose faces (clustering would defeat the pan); buckets are the shared day-span bucketing; each bucket's target yaw interpolates linearly from `sweep_start_yaw` (oldest) to `sweep_end_yaw` (newest), pitch target = pool mean; members beyond the Spread knob don't qualify and **empty buckets are skipped** (found on the real run — weekly buckets + a panning target leave many empty); the bucket's target yaw is recorded in the manifest (CSV column + contact-sheet cards). `--cluster` errors in sweep mode; constant stays the default. Tests: sweep picks the nearest-to-moving-target face per bucket (a far-off face never qualifies).

**Real renders (−30° → +30°, weekly):** Alice 183 frames (more than constant's 165 — the pan catches faces a fixed cluster misses), Bob 122, Carol 77, Loy 110. Direction note: with the default sign convention the pan runs screen-right → screen-left; swapping the two config keys flips it.
