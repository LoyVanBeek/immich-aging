---
id: WF-2
title: Is MediaPipe FaceMesh the right pose dependency in 2026?
labels: [wayfinder:research]
status: open
assignee: research-subagent
blocked-by: []
parent: ../map.md
---

## Question

Google has been pruning MediaPipe's legacy solutions; the design bet on FaceMesh (468 landmarks → yaw/pitch via PnP). Is the `mediapipe` pip package still a maintained, working path for Python ≥3.11 on Linux CPU in 2026 — and if not (or if something is clearly better), what is the right default among dlib 68-pt + OpenCV PnP, insightface, `face_alignment`, or 3DDFA-V2 for a small uv-managed tool that only needs "roughly" grade yaw/pitch? The answer picks the pose library for the build tickets (plan B stays: dlib).
