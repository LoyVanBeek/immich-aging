# immich-aging

Turn one person's [Immich](https://immich.app) photos into a **pose-consistent, chronological aging animation** — an MP4 of aligned face crops, ordered by capture date, so you can watch someone grow up (or older) frame by frame.

```
scan → pose → render
```

- **`scan <person>`** pulls the person's assets, every face, and preview pixels from Immich into a durable, incremental SQLite database (re-runs only fetch what changed).
- **`pose <person>`** runs MediaPipe Tasks FaceLandmarker on each face crop and records head yaw/pitch — plus an honest record of faces that couldn't be landmarked (`no_face`, `too_small`).
- **`render <person>`** clusters faces by pose, picks the best-covering direction, buckets the timeline, and writes aligned square crops (`frames/0001.jpg…`), a `<Person>.mp4`, and a manifest with deep links back into Immich for every frame.

Two tracks: **constant** (one head direction across the years — auto-picked or `--cluster N`) and **sweep** (the Pose target pans, e.g. looking left when young → right when old).

## Requirements

- Immich server **v3.2+** (client built and verified against v3.3.5)
- Python **3.11+** with [uv](https://docs.astral.sh/uv/); `ffmpeg` optional (MP4/GIF)
- An Immich API key with scopes `person.read`, `face.read`, `asset.read`, `asset.view`, `asset.download` (`person.statistics` optional)

## Quickstart

```sh
uv sync
printf 'IMMICH_BASE_URL=http://your-server:2283\nIMMICH_API_KEY=...\n' > .env
uv run immich-aging run "Grandma"          # scan → pose → render (constant)
uv run immich-aging render "Grandma" --track sweep --bucket-days 7   # left→right pan
```

Results land in `output/<Person>/<runstamp>/`: numbered `frames/`, `<Person>.mp4`, `manifest.csv`, and a self-contained `manifest.html` contact sheet — every card links to the photo in Immich, so mislabeled faces are one click away from a fix (`scan <person> --refresh-asset <id>` picks corrections up without a full re-scan).

## Example output

Rendered from **synthetic dummy faces** ([`scripts/make-example-faces.py`](scripts/make-example-faces.py) — no real photos):

![Example aging animation — five aligned frames of a synthetic face](docs/assets/example/example.gif)

`output/<Person>/<runstamp>/` looks like this — aligned square frames, an MP4, and a manifest with deep links back into Immich:

```csv
frame,asset_id,date,yaw,pitch,target_yaw,url
1,00000000-0000-0000-0000-000000000001,2015-06-01,-3.2,1.8,0.0,https://your-immich.example/photos/00000000-0000-0000-0000-000000000001
2,00000000-0000-0000-0000-000000000002,2022-03-14,2.6,-1.1,0.0,https://your-immich.example/photos/00000000-0000-0000-0000-000000000002
3,00000000-0000-0000-0000-000000000003,2030-01-20,1.4,2.7,0.0,https://your-immich.example/photos/00000000-0000-0000-0000-000000000003
4,00000000-0000-0000-0000-000000000004,2050-05-09,-1.7,0.9,0.0,https://your-immich.example/photos/00000000-0000-0000-0000-000000000004
5,00000000-0000-0000-0000-000000000005,2080-11-02,0.8,-2.3,0.0,https://your-immich.example/photos/00000000-0000-0000-0000-000000000005
```

## Knobs

CLI flags override `config.toml` (see `config.example.toml`): `--bucket-days 7` (weekly), `--fps`, `--frame-size`, `--max-spread` (the pose Spread knob, degrees), `--track constant|sweep`, `--sweep-start-yaw`/`--sweep-end-yaw`, `--list-clusters`, `--cluster N`, `--gif`, `--refresh`.

## The database

`immich-aging.db` is a **first-class artifact, not a cache** — it stores every face of every scanned asset, pose rows per (face, method, version), and soft-state staleness, and it never deletes. Schema and invariants: [`docs/db-schema.md`](docs/db-schema.md).

## Docs

- [`docs/design.md`](docs/design.md) — the settled design
- [`docs/db-schema.md`](docs/db-schema.md) — schema + invariants
- [`docs/adr/`](docs/adr/) — decision records
- [`GLOSSARY.md`](GLOSSARY.md) — the project's language
- [`wayfinder/`](wayfinder/) — the full design map: 10 decision tickets, resolutions, and the debugging history

## Known limitations

- Faces Immich's detector missed are invisible; pose accuracy is "roughly" grade.
- Years without an in-pose photo are skipped (no interpolation).
- The tool is strictly read-only against Immich.
