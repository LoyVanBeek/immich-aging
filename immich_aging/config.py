"""Config: TOML file + .env + CLI overrides.

Precedence: CLI overrides > config.toml > environment > defaults.
The API key is a secret — it lives in `.env` (git-ignored), never in config.toml.
"""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DB = "immich-aging.db"
DEFAULT_PREVIEWS = "previews"
DEFAULT_OUTPUT = "output"


def load_dotenv(path: Path = Path(".env")) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


@dataclass
class Config:
    db_path: str = DEFAULT_DB
    previews_dir: str = DEFAULT_PREVIEWS
    output_dir: str = DEFAULT_OUTPUT
    base_url: str = ""
    api_key: str = ""
    include_archived: bool = True
    # render knobs (consumed by WF-8/WF-9)
    track: str = "constant"  # constant | sweep
    max_spread_deg: float = 15.0
    bucket_months: int = 1
    frame_size: int = 512
    fps: float = 6.0
    sweep_start_yaw: float = -30.0
    sweep_end_yaw: float = 30.0
    pose_method: str = "mediapipe_facelandmarker"
    pose_method_version: str = "1"
    pose_min_bbox_px: int = 200


def load_config(config_path: str | None, overrides: dict | None = None) -> Config:
    load_dotenv()
    values: dict = {}
    path = Path(config_path) if config_path else Path("config.toml")
    if path.exists():
        values = tomllib.loads(path.read_text(encoding="utf-8"))

    cfg = Config(
        db_path=values.get("db_path", DEFAULT_DB),
        previews_dir=values.get("previews_dir", DEFAULT_PREVIEWS),
        output_dir=values.get("output_dir", DEFAULT_OUTPUT),
        base_url=values.get("immich", {}).get("base_url", ""),
        api_key=values.get("immich", {}).get("api_key", ""),
        include_archived=values.get("scan", {}).get("include_archived", True),
        track=values.get("render", {}).get("track", "constant"),
        max_spread_deg=values.get("render", {}).get("max_spread_deg", 15.0),
        bucket_months=values.get("render", {}).get("bucket_months", 1),
        frame_size=values.get("render", {}).get("frame_size", 512),
        fps=values.get("render", {}).get("fps", 6.0),
        sweep_start_yaw=values.get("render", {}).get("sweep_start_yaw", -30.0),
        sweep_end_yaw=values.get("render", {}).get("sweep_end_yaw", 30.0),
        pose_method=values.get("pose", {}).get("method", "mediapipe_facelandmarker"),
        pose_method_version=values.get("pose", {}).get("method_version", "1"),
        pose_min_bbox_px=values.get("pose", {}).get("min_bbox_px", 200),
    )

    cfg.base_url = os.environ.get("IMMICH_BASE_URL", cfg.base_url).rstrip("/")
    cfg.api_key = os.environ.get("IMMICH_API_KEY", cfg.api_key)

    for key, value in (overrides or {}).items():
        if value is not None:
            setattr(cfg, key, value)
    return cfg
