---
id: WF-4
title: API key + server URL recorded and verified
labels: [wayfinder:task]
status: closed
assignee: agent
blocked-by: []
parent: ../map.md
---

## Question

Create (or verify) an Immich API key carrying at least `person.read`, `face.read`, `asset.read`, `asset.view`, `asset.download`; record the server base URL; store the key untracked (git-ignored `.env`). Resolution = where the key lives + a one-call smoke test (`GET /people` or `GET /search/person`) succeeding from this machine.

Human-side checklist (~2 minutes):

- [ ] Immich web → Account Settings → API Keys → create a new key (or confirm an existing key's scopes)
- [ ] Put `IMMICH_BASE_URL` and `IMMICH_API_KEY` into `.env`
- [ ] Confirm `.env` is git-ignored

## Resolution

Resolved 2026-11-30. The owner created the key and `.env`; the verification half went further than the checklist:

- `.env` confirmed git-ignored (`git check-ignore`); key loaded (43 chars, `<redacted>`), base URL corrected by the agent: server v3.3.5 answers on Immich's default port — `http://immich.example:2283` (port-less URL was connection-refused; ping 200 on :2283).
- All **scan-critical** endpoints verified live against the real server: `GET /people` (504 people, 205 named), nested `POST /search/metadata` with `personIds` filter (person filter ground-truthed: sampled assets across the timeline carry the person's face), `GET /faces`, `GET /assets/{id}/thumbnail?size=preview`.
- Two server-dialect facts recorded and handled in the client (v3.3.5 ≠ the docs' v3.2+ shape): `filter.visibility` must be an **object** (`{"in": ["timeline", "archive"]}` — enum is `archive|timeline|hidden|locked`; trash excluded by default), and the cursor lives inside `assets.nextCursor` (`assets.total`/`count` are page-local echoes — never trusted).
- Known gap (cosmetic): the key lacks `person.statistics`, so per-person asset counts need a cursor walk. Add that scope later if wanted; nothing in Scan/Render uses it.

First real scan target pending the owner's pick (Alice verified at 9,496 assets — likely misdated scans in the early tail; chronological pipeline will surface it).
