---
id: WF-6
title: Scaffold + Scan — project skeleton and the expensive run
labels: [wayfinder:task]
status: open
assignee: agent
blocked-by: [WF-5]
parent: ../map.md
---

## Question

What must exist for Scan to be done? uv-managed pyproject (Python ≥3.11) with the CLI skeleton `scan <person>` / `render <person>` / `run`; TOML config + CLI overrides (Spread knob, bucket size, frame size, fps, track mode, sweep start/end yaw, output dir); Immich client against v3.2+ nested search (personIds filter, archived included, trashed/locked excluded, `fileCreatedAt` asc, cursor pagination) + `GET /faces` per asset. Scan fills the Database per the WF-5 schema and re-runs incrementally (new photos appended, pose recomputed only for new/changed assets, nothing deleted). Resolution = a populated, re-runnable Database against the real server.
