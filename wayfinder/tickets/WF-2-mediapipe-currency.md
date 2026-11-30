---
id: WF-2
title: Is MediaPipe FaceMesh the right pose dependency in 2026?
labels: [wayfinder:research]
status: closed
assignee: research-subagent
blocked-by: []
parent: ../map.md
---

## Question

Google has been pruning MediaPipe's legacy solutions; the design bet on FaceMesh (468 landmarks → yaw/pitch via PnP). Is the `mediapipe` pip package still a maintained, working path for Python ≥3.11 on Linux CPU in 2026 — and if not (or if something is clearly better), what is the right default among dlib 68-pt + OpenCV PnP, insightface, `face_alignment`, or 3DDFA-V2 for a small uv-managed tool that only needs "roughly" grade yaw/pitch? The answer picks the pose library for the build tickets (plan B stays: dlib).

## Resolution

Resolved 2026-11-30. Findings: [research-notes/mediapipe-currency.md](../../research-notes/mediapipe-currency.md) (commit `c77dede`; the throwaway-branch convention collapsed because the branch already existed when the agent resumed after a restart — the findings landed on main, which is where they belong anyway).

**Keep Google, switch APIs**: default = MediaPipe Tasks **FaceLandmarker** (`mediapipe >= 1.2.3`, Nov 2026, actively maintained, py3.9–3.14 via one wheel). The legacy `mp.solutions.face_mesh` API is gone from every current wheel, so the original plan needed a change regardless. FaceLandmarker is a strict upgrade for us: 478 3D landmarks **and** a first-class pose output — `output_facial_transformation_matrixes=True` returns the 4×4 canonical→observed matrix; yaw/pitch read off its rotation block, no solvePnP needed. Vendor `assets/face_landmarker.task` (~3.6 MB, Apache-2.0) so nothing downloads at runtime. Verified locally on CPython 3.11 and 3.14, CPU-only.

Fallbacks in order: (1) legacy-API pin `mediapipe==0.10.21` (last release with the old API; py ≤ 3.12 forever, forces `numpy<2`); (2) dlib 68-pt + solvePnP — maintained, but sdist-only builds and the landmark model's training-data license is **non-commercial**.

Consequences applied: WF-3 and WF-7 reworded from FaceMesh/PnP to FaceLandmarker/pose-matrix; `pose.method` default renamed to `mediapipe_facelandmarker` in config and design docs.
