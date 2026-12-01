---
id: WF-9
title: Render (sweep) — the left-to-right pan across the years
labels: [wayfinder:task]
status: open
assignee: agent
blocked-by: [WF-8]
parent: ../map.md
---

## Question

What must exist for sweep rendering to be done? Per-bucket Pose target interpolated linearly from a start yaw to an end yaw across the whole span (config keys; pitch untouched); same Winner rule (closest to that bucket's target within the Spread knob, empty buckets skipped); constant remains the default mode.
