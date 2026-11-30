---
id: WF-3
title: Does FaceLandmarker yaw/pitch pass the eyeball test on real photos?
labels: [wayfinder:prototype]
status: open
assignee:
blocked-by: [WF-2, WF-4]
parent: ../map.md
---

## Question

The Spread knob and the cluster/Coverage logic are only as good as the Pose numbers. Build the smallest throwaway script that runs the FaceLandmarker pose path on a handful of the user's real photos (frontal, three-quarter, profile, tilted — from the Database or direct downloads) and draws the estimated yaw/pitch on each; then eyeball the overlays together with the owner. Decision: does estimated Pose track human judgment within a few degrees, closely enough for "roughly same direction" — and if not, which fix (dlib PnP, more landmarks, filtering profiles out) is good enough?
