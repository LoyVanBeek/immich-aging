---
id: WF-5
title: Database schema — durable, incremental, all-faces
labels: [wayfinder:grilling]
status: open
assignee:
blocked-by: []
parent: ../map.md
---

## Question

What exactly does `immich-aging.db` look like? Tables and keys for: persons, assets (Immich ids, capture dates, source dims, visibility), faces (bbox, person assignment), pose rows (yaw/pitch + estimation method+version), and scan bookkeeping (last-seen revision so incremental Scans append/update and never delete). Plus the schema-versioning/migration policy as the Pose method evolves. It must be documented and SQL-queryable so the agreed future uses (sweep tracks now; analytics, multi-person queries later) need no re-scan. Grilling session: settle schema + migration rules and record them as the schema doc the build implements.
