---
id: WF-7
title: Pose into the Database — FaceLandmarker → yaw/pitch rows
labels: [wayfinder:task]
status: open
assignee: agent
blocked-by: [WF-2, WF-3, WF-6]
parent: ../map.md
---

## Question

What must exist for pose estimation to be done? MediaPipe Tasks **FaceLandmarker** (`mediapipe >= 1.2.3`, `output_facial_transformation_matrixes=True`) → yaw/pitch read from the canonical→observed 4×4 pose matrix for the target Person's faces, computed from preview thumbnails with bboxes scaled from original dims; the `assets/face_landmarker.task` bundle vendored (done, sha256 64184e22…). WF-3's learned constraints are part of the contract: skip+flag faces with bbox <200px in the original (`status = 'too_small'`), upscale borderline crops ≤4× before inference, write `status = 'no_face'` rows for Immich false positives, `ok` rows with yaw/pitch otherwise; pose rows written with method+version; sanity bounds (|yaw|, |pitch| ≤ 90°); a re-pose path when the estimation method changes so old rows stay traceable.
