---
id: WF-6
title: Scaffold + Scan — project skeleton and the expensive run
labels: [wayfinder:task]
status: closed
assignee: agent
blocked-by: [WF-5]
parent: ../map.md
---

## Question

What must exist for Scan to be done? uv-managed pyproject (Python ≥3.11) with the CLI skeleton `scan <person>` / `render <person>` / `run`; TOML config + CLI overrides (Spread knob, bucket size, frame size, fps, track mode, sweep start/end yaw, output dir); Immich client against v3.2+ nested search (personIds filter, archived included, trashed/locked excluded, `fileCreatedAt` asc, cursor pagination) + `GET /faces` per asset. Scan fills the Database per the WF-5 schema and re-runs incrementally (new photos appended, pose recomputed only for new/changed assets, nothing deleted). Resolution = a populated, re-runnable Database against the real server.

## Resolution

Resolved 2026-11-30. Build: uv/pyproject (`httpx` only), CLI + config (TOML/env/CLI precedence, `.env` git-ignored), Immich client (v3.3.5 dialect: visibility-as-object `{"in": [...]}`, cursor under `assets`, match-list person search), incremental Scan with soft-state `missing_at`, all-faces storage, `scan_runs` bookkeeping. Smoke-tested against a fake server (incremental add/update, cursor paging, all-faces, never-delete) — 2 passing.

**Real-server proof (Alice):**
- First scan: `assets seen=9496 new=9496 | faces new=21142 | 1241s` — 9,496 previews (~4 GB), 209 persons encountered, date span 2005-07-10 → 2026-11-30 (pre-birth tail = misdated scans / cluster noise, surfaced honestly).
- Incremental re-scan: `new=0 updated=0 missing=0 | 100.9s` — all skips, no dupes, no false staleness.
- Two restart-race scars handled along the way (see map Notes git-hygiene rule); `resolve_person` list-shape fix and the server-dialect fixes are in the client.
