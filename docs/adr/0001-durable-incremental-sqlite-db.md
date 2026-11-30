# The SQLite database is a durable artifact, not a cache

At thousands-of-photos scale a Scan costs minutes of downloads plus one faces-API call per asset, and the tool's owner wants to reuse image→pose data for future analyses (sweep tracks now; analytics and multi-person queries later). We therefore store every scanned asset and **every** face (all persons', since the API returns them anyway) with computed Pose in a durable, incremental SQLite database (`immich-aging.db`): re-scans append new photos and recompute Pose only for new/changed assets, never delete.

## Considered Options

- **Disposable cache** (rejected): destroys exactly the data the owner wants to keep, and makes every tuning re-run pay the full Scan cost.
- **Durable but full-rebuild** (rejected): keeps the file but re-derives Pose from scratch each Scan; slower tuning loops for no benefit.

## Consequences

- The schema is a public contract and needs versioning; Pose rows carry method+version so re-computation stays traceable.
- Render works fully offline against the Database; the network is Scan's problem only.
