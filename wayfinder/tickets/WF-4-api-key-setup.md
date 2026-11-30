---
id: WF-4
title: API key + server URL recorded and verified
labels: [wayfinder:task]
status: open
assignee:
blocked-by: []
parent: ../map.md
---

## Question

Create (or verify) an Immich API key carrying at least `person.read`, `face.read`, `asset.read`, `asset.view`, `asset.download`; record the server base URL; store the key untracked (git-ignored `.env`). Resolution = where the key lives + a one-call smoke test (`GET /people` or `GET /search/person`) succeeding from this machine.

Human-side checklist (~2 minutes):

- [ ] Immich web → Account Settings → API Keys → create a new key (or confirm an existing key's scopes)
- [ ] Put `IMMICH_BASE_URL` and `IMMICH_API_KEY` into `.env`
- [ ] Confirm `.env` is git-ignored
