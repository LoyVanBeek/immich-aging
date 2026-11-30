---
id: WF-3
title: Does FaceLandmarker yaw/pitch pass the eyeball test on real photos?
labels: [wayfinder:prototype]
status: closed
assignee: agent
blocked-by: [WF-2, WF-4]
parent: ../map.md
---

## Question

The Spread knob and the cluster/Coverage logic are only as good as the Pose numbers. Build the smallest throwaway script that runs the FaceLandmarker pose path on a handful of the user's real photos (frontal, three-quarter, profile, tilted — from the Database or direct downloads) and draws the estimated yaw/pitch on each; then eyeball the overlays together with the owner. Decision: does estimated Pose track human judgment within a few degrees, closely enough for "roughly same direction" — and if not, which fix (dlib PnP, more landmarks, filtering profiles out) is good enough?

## Resolution

Resolved 2026-11-30 — **passes the eyeball test**. Prototype: [prototype/pose_probe.py](../../prototype/pose_probe.py), overlays in `prototype/out/` (24 monthly samples across Alice's timeline, 12 landmarkable).

- **Convention locked** (verified on near-frontal, combined yaw+pitch, and a 74.5° tilt): `pitch = -asin(R[2][1])`, `yaw = atan2(R[2][0], R[2][2])`, `roll = atan2(R[0][1], R[1][1])` on the rotation block of the canonical→observed matrix. Down = negative pitch; one turn direction = one yaw sign, consistently.
- **Learned constraints** (folded into WF-7): faces under ~200px bbox in the original are unlandmarkable at preview scale (upscale small crops ≤4× when 200–256px); Immich false positives are common in Alice's early data (bedsheets, swaddles — the 2020–2022 sweep landmarked only ~50% of bboxes).
- **Owner policy**: spurious bboxes are **flagged in the Database**, not just logged → schema migration **v2** adds `poses.status` (`ok` | `no_face` | `too_small`); new glossary term: *Spurious face*.
