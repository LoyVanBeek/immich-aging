"""Generate the README's example output from synthetic dummy faces.

Five ages of the same fictional cartoon face, drawn deterministically with
OpenCV — no real photos anywhere. The frames are aligned square crops in the
exact format the pipeline produces: 512×512, eyes level at 42% height,
interocular distance 40% of the frame.

Usage: uv run python scripts/make-example-faces.py [output-dir]
"""
from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

SIZE = 512
CX = SIZE // 2
EYE_Y = int(SIZE * 0.42)
EYE_DX = int(SIZE * 0.40 / 2)  # half the interocular distance

SKIN = (168, 196, 232)          # BGR
SKIN_SHADOW = (150, 180, 220)
BG = (238, 238, 238)
DARK = (60, 45, 40)
HAIR_YOUNG = (70, 135, 185)     # sandy blond, BGR
HAIR_GRAY = (110, 140, 165)
HAIR_WHITE = (245, 245, 245)
BLUSH = (170, 190, 245)

# per-age tuning: hair color, hair top coverage, face height, extras
PROFILES = {
    5:  dict(hair=HAIR_YOUNG, hair_h=78, recede=0, face_h=170, freckles=True,
             smile=0.9, wrinkles=False, glasses=False),
    12: dict(hair=HAIR_YOUNG, hair_h=84, recede=0, face_h=180, freckles=True,
             smile=1.0, wrinkles=False, glasses=False),
    20: dict(hair=HAIR_YOUNG, hair_h=88, recede=0, face_h=190, freckles=False,
             smile=1.0, wrinkles=False, glasses=False),
    40: dict(hair=HAIR_GRAY, hair_h=80, recede=18, face_h=192, freckles=False,
             smile=1.05, wrinkles=True, glasses=False),
    70: dict(hair=HAIR_WHITE, hair_h=66, recede=26, face_h=190, freckles=False,
             smile=1.1, wrinkles=True, glasses=True),
}
FRECKLES = [(CX - 60, EYE_Y + 38), (CX - 40, EYE_Y + 50), (CX - 70, EYE_Y + 60),
            (CX + 60, EYE_Y + 38), (CX + 40, EYE_Y + 50), (CX + 70, EYE_Y + 60),
            (CX - 18, EYE_Y + 44), (CX + 18, EYE_Y + 44)]


def face_image(age: int) -> np.ndarray:
    p = PROFILES[age]
    img = np.full((SIZE, SIZE, 3), BG, np.uint8)

    face_h = p["face_h"]
    head_cy = EYE_Y + int(face_h * 0.42)
    # head
    cv2.ellipse(img, (CX, head_cy), (148, face_h // 2), 0, 0, 360, SKIN, -1)
    cv2.ellipse(img, (CX, head_cy), (148, face_h // 2), 0, 0, 360, SKIN_SHADOW, 3)
    # ears: tucked against the head, just above eye level
    for dx in (-138, 138):
        cv2.ellipse(img, (CX + dx, EYE_Y - 12), (16, 26), 0, 0, 360, SKIN, -1)
        cv2.ellipse(img, (CX + dx, EYE_Y - 12), (16, 26), 0, 0, 360, SKIN_SHADOW, 2)

    # hair: cap whose flat edge sits just above the brows, receding with age
    hair_cy = EYE_Y - 36 - p["recede"]
    cv2.ellipse(img, (CX, hair_cy), (150 - p["recede"], p["hair_h"]),
                0, 180, 360, p["hair"], -1)
    cv2.ellipse(img, (CX, hair_cy), (150 - p["recede"], p["hair_h"]),
                0, 180, 360, SKIN_SHADOW, 2)

    # eyes: white + pupil + highlight, level by construction
    for dx in (-EYE_DX, EYE_DX):
        cv2.ellipse(img, (CX + dx, EYE_Y), (27, 16), 0, 0, 360, (255, 255, 255), -1)
        cv2.circle(img, (CX + dx, EYE_Y), 9, (90, 70, 50), -1)
        cv2.circle(img, (CX + dx - 3, EYE_Y - 3), 3, (255, 255, 255), -1)
        # brows
        brow_y = EYE_Y - 24
        cv2.line(img, (CX + dx - 32, brow_y + 4), (CX + dx + 32, brow_y),
                 DARK if age < 70 else HAIR_GRAY, 6)

    # nose
    cv2.line(img, (CX, EYE_Y + 26), (CX, EYE_Y + 72), SKIN_SHADOW, 4)
    cv2.ellipse(img, (CX, EYE_Y + 76), (16, 8), 0, 200, 340, SKIN_SHADOW, 4)

    # mouth: smile arc, wider for adults
    mouth_w = int(46 * p["smile"])
    cv2.ellipse(img, (CX, EYE_Y + 118), (mouth_w, int(22 * p["smile"])),
                0, 15, 165, DARK, 5)

    if p["freckles"]:
        for (x, y) in FRECKLES:
            cv2.circle(img, (x, y), 3, (120, 130, 150), -1)
    if p["wrinkles"]:
        for dx in (-1, 1):  # crow's feet
            for k in (0, 8, 16):
                cv2.line(img, (CX + dx * (EYE_DX + 30), EYE_Y + k - 4),
                         (CX + dx * (EYE_DX + 52), EYE_Y + k + 8), (150, 160, 175), 2)
        cv2.line(img, (CX - mouth_w - 8, EYE_Y + 112), (CX - mouth_w + 6, EYE_Y + 130),
                 (150, 160, 175), 2)
        cv2.line(img, (CX + mouth_w + 8, EYE_Y + 112), (CX + mouth_w - 6, EYE_Y + 130),
                 (150, 160, 175), 2)
    if p["glasses"]:
        for dx in (-EYE_DX, EYE_DX):
            cv2.circle(img, (CX + dx, EYE_Y), 36, (40, 40, 40), 4)
        cv2.line(img, (CX - EYE_DX + 36, EYE_Y), (CX + EYE_DX - 36, EYE_Y), (40, 40, 40), 4)
    return img


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/assets/example/frames")
    out.mkdir(parents=True, exist_ok=True)
    for index, age in enumerate(sorted(PROFILES), start=1):
        path = out / f"{index:04d}.jpg"
        cv2.imwrite(str(path), face_image(age), [cv2.IMWRITE_JPEG_QUALITY, 92])
        print(f"{path} (age {age})")


if __name__ == "__main__":
    main()
