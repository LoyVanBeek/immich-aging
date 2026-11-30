---
id: WF-1
title: Immich API facts — what the server gives vs what the tool computes
labels: [wayfinder:research]
status: closed
assignee: research-subagent
blocked-by: []
parent: ../map.md
---

## Question

What can the Immich HTTP API give `immich-aging` — people, per-face data, chronology, image bytes, auth and paging — and what must the tool compute itself (Pose, crops, confidence)?

## Resolution

Researched against the current OpenAPI spec (`open-api/immich-openapi-specs.json` on main, backing [api.immich.app](https://api.immich.app/)); current stable v3.4.2 (Nov 2026).

**People & faces**
- `GET /people` (page/size ≤ 1000, `hasNextPage`), `GET /search/person?name=` for name lookup, `GET /people/{id}` → `PersonResponseDto`, `GET /people/{id}/statistics` → asset count.
- No person→assets endpoint: the supported path is `POST /search/metadata` with a person filter.
- `GET /faces?id=<assetId>` → `AssetFaceResponseDto[]` per asset: `id`, `boundingBoxX1/Y1/X2/Y2` (pixels, relative to the source image), `imageWidth`/`imageHeight`, embedded `person`, `sourceType`. **No detection score, no landmarks, no yaw/pitch/roll — confirmed absent from the schema.** Immich's ML computes 5-point landmarks internally but discards them.

**Chronology**
- `AssetResponseDto.fileCreatedAt` — authoritative UTC capture timestamp for sorting; `localDateTime` — EXIF local time (month grouping); `exifInfo.dateTimeOriginal` with `withExif: true`.

**Image bytes**
- Original: `GET /assets/{id}/original` (needs `asset.download`). Preview/thumbnail: `GET /assets/{id}/thumbnail?size=thumbnail|preview|fullsize`. Only a per-person avatar crop exists (`GET /people/{id}/thumbnail`) — **no per-face thumbnails; the tool crops from the bbox itself**, scaling from original dims when working from previews.

**Auth & paging**
- Header `x-api-key: <key>` (`x-immich-api-key` in some docs is a typo). Scopes needed: `person.read`, `face.read`, `asset.read`, `asset.view`, `asset.download`.
- `POST /search/metadata`: cursor pagination (`size` ≤ 1000, `cursor`/`nextCursor`), and since v3.2.0 nested `filter` + `orderBy` (flat params deprecated). One call can filter personIds + `takenAt` range + sort `fileCreatedAt asc` + embed EXIF.

**Version notes**
- v3.0.0 (Jul 2026): asset responses stopped embedding faces in `people`; `GET /faces` per asset required. v3.2.0 (Sep 2026): Search v2 nested filters + cursor pagination. Target the v3.2+ API.

**Implications for the tool**
1. Pose must be computed by the tool (nothing available from the API).
2. Face crops must be cut by the tool from the bbox.
3. Detection confidence is unavailable — filter by bbox sanity or run an own detector.
4. One `GET /faces` per asset ⇒ thousands of calls ⇒ a durable local database is mandatory.
5. Order by `fileCreatedAt`; handle missing-EXIF assets.
6. Client targets v3.2+ nested search + `GET /faces`; avoid deprecated flat params and `PUT /people/{id}`.
