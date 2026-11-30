# immich-aging

Turns one Person's Immich photos into a chronologically ordered, pose-consistent, aligned face-crop animation — and keeps a durable record of every face's pose for future reuse.

## Language

### Immich side

**Person**:
An identity in Immich's face recognition; the subject an animation is made for.
_Avoid_: subject, individual, people-entry

**Face**:
One detected instance of a Person in one photo, carrying a bounding box in the source image.
_Avoid_: detection, head

### Pose

**Pose**:
A Face's head orientation, expressed as Yaw and Pitch in degrees. Roll is deliberately excluded — alignment removes it.
_Avoid_: direction, gaze, angle

**Yaw**:
Left/right head turn, in degrees from frontal.
_Avoid_: pan, rotation

**Pitch**:
Up/down head tilt, in degrees from frontal.
_Avoid_: nod

**Pose target**:
The direction a frame must match; each Time bucket has its own.
_Avoid_: anchor, reference photo (the rejected anchor design)

**Pose track**:
How the Pose target moves over the timeline: **constant** (one direction throughout) or **sweep** (yaw pans across the years).
_Avoid_: mode, path

**Sweep**:
A Pose track whose Yaw interpolates from a start to an end angle across the whole span — e.g. looking left while young, right while old.
_Avoid_: pan, morph

**Pose cluster**:
A group of Faces whose Pose sits within the Spread knob of a common center; the source of auto constant tracks.
_Avoid_: bin, bucket (reserved for Time bucket)

**Spread knob**:
The single tunable: max degrees of Yaw and Pitch between a Face's Pose and the Pose target for the Face to qualify.
_Avoid_: tolerance, threshold, confidence

**Spurious face**:
A Face whose recorded bbox contains no landmarkable face — Immich's detector misfired. Excluded from pose computation and flagged in the Database (`poses.status = 'no_face'`).
_Avoid_: false positive, bad face

### Timeline

**Time bucket**:
The chronological sampling window — a span of days aligned from the cluster's earliest date (7 = weekly, 30 ≈ monthly); at most one frame per bucket.
_Avoid_: period, cluster

**Winner**:
The qualifying Face that represents a Time bucket — the one whose Pose is closest to that bucket's Pose target.
_Avoid_: best match, pick

**Coverage**:
The number of Time buckets a Pose cluster (or track) can fill with a qualifying Face; drives auto-selection of the constant track.
_Avoid_: fill rate, completeness

### Runs & artifacts

**Scan**:
The run that pulls a Person's assets, all Faces, and preview pixels from Immich into the Database; incremental and never destructive.
_Avoid_: sync, fetch, index, import

**Render**:
The offline run that turns Database contents into aligned numbered frames (and optionally MP4/GIF) for one Pose track; needs no network.
_Avoid_: build, export, generate

**Database**:
`immich-aging.db`, the durable SQLite record of image→pose for every scanned Face — a first-class artifact, never a cache.
_Avoid_: cache, store, scratch DB

**Frame**:
One numbered output image: the aligned square crop of a Time bucket's Winner.
_Avoid_: still, photo
