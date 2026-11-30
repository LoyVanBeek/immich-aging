---
id: WF-5
title: Database schema — durable, incremental, all-faces
labels: [wayfinder:grilling]
status: closed
assignee: agent
blocked-by: []
parent: ../map.md
---

## Question

What exactly does `immich-aging.db` look like? Tables and keys for: persons, assets (Immich ids, capture dates, source dims, visibility), faces (bbox, person assignment), pose rows (yaw/pitch + estimation method+version), and scan bookkeeping (last-seen revision so incremental Scans append/update and never delete). Plus the schema-versioning/migration policy as the Pose method evolves. ## Resolution

Settled 2026-11-30 by grilling (six decisions, all recorded). Full spec: [docs/db-schema.md](../../docs/db-schema.md). The gist:

- **Pose history kept**: one immutable `poses` row per (face, method, method_version); render pins the method from config; switching pose methods never destroys old numbers.
- **Soft-state staleness**: an asset that vanishes from the person's set gets `missing_at` set; rows are kept, renders/queries exclude it. No hard delete, no prune command.
- **Preview pixels as files** in a cache dir; the DB stores only `preview_path` (~1 GB of pixels never enters SQLite).
- **No render records** (owner's call, against my recommendation): the DB records scans only; render reproducibility comes from config flags.
- **Versioned migrations**: `schema_version` stamp + idempotent migrations on open; the DB is never recreated.
- **Pose computed for the target person only**; the schema takes no position, so other persons can be backfilled later.

`scan_runs` bookkeeping included per the ticket question (assets seen/added/updated/missing, faces, poses).

