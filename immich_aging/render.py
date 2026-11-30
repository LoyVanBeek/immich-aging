"""Render: turns Database contents into aligned numbered frames (+ optional MP4).

Not built yet — by design. WF-7 writes pose rows, WF-8 implements the constant
track (clusters, Coverage, buckets, Winners, alignment, frames), WF-9 the sweep
track. This skeleton keeps the `render`/`run` CLI surface stable from day one.
"""
from __future__ import annotations

from .config import Config


def run_render(cfg: Config, person_name: str) -> None:
    raise SystemExit(
        "render is not built yet: pose estimation (WF-7) and the render tickets "
        "(WF-8 constant, WF-9 sweep) come next on the map. `scan` works today."
    )
