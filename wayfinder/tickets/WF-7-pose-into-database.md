---
id: WF-7
title: Pose into the Database — FaceLandmarker → yaw/pitch rows
labels: [wayfinder:task]
status: open
assignee:
blocked-by: [WF-2, WF-3, WF-6]
parent: ../map.md
---

## Question

What must exist for pose estimation to be done? MediaPipe Tasks **FaceLandmarker** (`mediapipe >= 1.2.3`, `output_facial_transformation_matrixes=True`) → yaw/pitch read from the canonical→observed 4×4 pose matrix for the target Person's faces, computed from preview thumbnails with bboxes scaled from original dims; the `assets/face_landmarker.task` bundle vendored (Apache-2.0, no runtime download); pose rows written with method+version; a failure policy (exclude + count in a log line); sanity bounds (|yaw|, |pitch| ≤ 90°); and a re-pose path when the estimation method changes so old rows stay traceable.
