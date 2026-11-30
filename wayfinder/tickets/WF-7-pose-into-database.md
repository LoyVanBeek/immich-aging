---
id: WF-7
title: Pose into the Database — FaceMesh/PnP → yaw/pitch rows
labels: [wayfinder:task]
status: open
assignee:
blocked-by: [WF-2, WF-3, WF-6]
parent: ../map.md
---

## Question

What must exist for pose estimation to be done? FaceMesh landmarks (+ PnP, generic 3D model) → yaw/pitch for the target Person's faces, computed from preview thumbnails with bboxes scaled from original dims; pose rows written with method+version; a FaceMesh-failure policy (exclude + count in a log line); sanity bounds (|yaw|, |pitch| ≤ 90°); and a re-pose path when the estimation method changes so old rows stay traceable.
