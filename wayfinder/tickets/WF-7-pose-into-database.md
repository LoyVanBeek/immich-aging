---
id: WF-7
title: Pose into the Database — FaceLandmarker → yaw/pitch rows
labels: [wayfinder:task]
status: closed
assignee: agent
blocked-by: [WF-2, WF-3, WF-6]
parent: ../map.md
---

## Question

What must exist for pose estimation to be done? MediaPipe Tasks **FaceLandmarker** (`mediapipe >= 1.2.3`, `output_facial_transformation_matrixes=True`) → yaw/pitch read from the canonical→observed 4×4 pose matrix for the target Person's faces, computed from preview thumbnails with bboxes scaled from original dims; the `assets/face_landmarker.task` bundle vendored (done, sha256 64184e22…). WF-3's learned constraints are part of the contract: skip+flag faces with bbox <200px in the original (`status = 'too_small'`), upscale borderline crops ≤4× before inference, write `status = 'no_face'` rows for Immich false positives, `ok` rows with yaw/pitch otherwise; pose rows written with method+version; sanity bounds (|yaw|, |pitch| ≤ 90°); a re-pose path when the estimation method changes so old rows stay traceable.

## Resolution

Resolved 2026-11-30. Build: `pose <person>` command (+ `run` = scan → pose → render), `pose.py` with the WF-3 constraints, incremental fills for the pinned (method, version) pair, `--re-pose` replaces that pair only; `min_bbox_px` is a config knob (changing it ⇒ bump `method_version` to re-judge). 4 tests passing (statuses, unreadable-skip, incremental, re-pose, convention pin).

**Real run (Alice, 77.7s):** 9,708 target faces → **463 ok**, 2,159 `no_face` (Immich false positives — recorded), 7,086 `too_small`, 0 unreadable. The 463 cover **73 distinct months, all of 2020–2026** (~66/year — enough for monthly buckets); yaw spans ±60°, pitch −45…+40 — clustering has material. Nothing before 2020 passed the threshold, and Alice's Immich `birthDate` (2010-01-01) says the 2005–2019 tail is chronologically impossible for this person anyway (misdated scans / cluster contamination) → Render gets a birthDate sanity rule (folded into WF-8). Wider span later = lower `min_bbox_px` + bump `method_version` (77s per sweep).
