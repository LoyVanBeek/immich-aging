"""immich-aging CLI: `scan <person>` / `render <person>` / `run <person>`."""
from __future__ import annotations

import argparse

from . import __version__, pose, render, scan
from .config import load_config


def _add_scan_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", help="TOML config path (default: ./config.toml)")
    parser.add_argument("--db", help="SQLite database path")
    parser.add_argument("--previews", help="directory for preview thumbnails")
    parser.add_argument(
        "--include-archived",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="count archived photos as candidates (default: yes)",
    )


def _add_render_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--output-dir")
    parser.add_argument("--track", choices=["constant", "sweep"])
    parser.add_argument("--max-spread", type=float, help="Spread knob in degrees")
    parser.add_argument("--bucket-days", type=int,
                        help="Time bucket span in days (7=weekly, 30≈monthly)")
    parser.add_argument("--frame-size", type=int)
    parser.add_argument("--fps", type=float)
    parser.add_argument("--sweep-start-yaw", type=float)
    parser.add_argument("--sweep-end-yaw", type=float)


def _print_scan_summary(summary: dict) -> None:
    print(f"Scan complete: {summary['person']}")
    print(
        f"assets seen={summary['assets_seen']} new={summary['assets_added']} "
        f"updated={summary['assets_updated']} "
        f"missing={summary['assets_marked_missing']} | "
        f"faces new={summary['faces_added']} | {summary['elapsed_s']}s"
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="immich-aging",
        description="Turn one person's Immich photos into a pose-consistent aging animation.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    scan_p = sub.add_parser(
        "scan", help="pull a person's assets, faces, and previews into the Database"
    )
    scan_p.add_argument("person")
    _add_scan_options(scan_p)
    scan_p.add_argument("--refresh", action="store_true",
                        help="refetch faces for every asset (label corrections don't bump updatedAt)")
    scan_p.add_argument("--refresh-asset", action="append", default=None, metavar="ASSET_ID",
                        help="refetch faces for one asset (repeatable; id from the manifest)")

    render_p = sub.add_parser(
        "render", help="render frames (+ optional MP4) from the Database — offline"
    )
    render_p.add_argument("person")
    _add_scan_options(render_p)
    _add_render_options(render_p)
    render_p.add_argument("--list-clusters", action="store_true",
                          help="print pose clusters with coverage and exit")
    render_p.add_argument("--cluster", type=int,
                          help="render cluster #N (default: best coverage; see --list-clusters)")
    render_p.add_argument("--gif", action="store_true", help="also write a GIF")

    run_p = sub.add_parser("run", help="scan, then pose, then render")
    run_p.add_argument("person")
    _add_scan_options(run_p)
    run_p.add_argument("--refresh", action="store_true",
                       help="refetch faces for every asset during the scan phase")
    run_p.add_argument("--refresh-asset", action="append", default=None, metavar="ASSET_ID")
    _add_render_options(run_p)

    pose_p = sub.add_parser("pose", help="compute FaceLandmarker yaw/pitch for a person's faces into the Database")
    pose_p.add_argument("person")
    pose_p.add_argument("--config")
    pose_p.add_argument("--db")
    pose_p.add_argument("--previews")
    pose_p.add_argument(
        "--re-pose",
        action="store_true",
        help="recompute rows for the pinned pose method+version (other methods untouched)",
    )

    args = parser.parse_args(argv)

    if args.command == "pose":
        cfg = load_config(
            args.config, {"db_path": args.db, "previews_dir": args.previews}
        )
        counts = pose.run_pose(cfg, args.person, re_pose=args.re_pose)
        print(
            f"Pose complete: {counts['person']} — faces={counts['faces']} "
            f"already_posed={counts['already_posed']} ok={counts['ok']} "
            f"no_face={counts['no_face']} too_small={counts['too_small']} "
            f"unreadable={counts['skipped_unreadable']} | {counts['elapsed_s']}s"
        )
        return

    if args.command == "scan":
        cfg = load_config(
            args.config,
            {
                "db_path": args.db,
                "previews_dir": args.previews,
                "include_archived": args.include_archived,
            },
        )
        if not cfg.base_url or not cfg.api_key:
            raise SystemExit(
                "Immich server not configured — set IMMICH_BASE_URL and "
                "IMMICH_API_KEY (in .env) or [immich] in config.toml."
            )
        _print_scan_summary(
            scan.run_scan(
                cfg, args.person,
                refresh_assets=args.refresh_asset, refresh_all=args.refresh,
            )
        )
        return

    if args.command == "render":
        cfg = load_config(
            args.config,
            {
                "db_path": args.db,
                "output_dir": args.output_dir,
                "track": args.track,
                "max_spread_deg": args.max_spread,
                "bucket_days": args.bucket_days,
                "frame_size": args.frame_size,
                "fps": args.fps,
                "sweep_start_yaw": args.sweep_start_yaw,
                "sweep_end_yaw": args.sweep_end_yaw,
            },
        )
        if args.list_clusters:
            render.list_clusters(cfg, args.person)
            return
        counts = render.run_render(
            cfg, args.person, cluster_override=args.cluster, gif=args.gif
        )
        print(
            f"Render complete: {counts['person']} — cluster #{counts['cluster_index']} "
            f"({counts['faces_in_cluster']} faces), {counts['frames']} frames, "
            f"video={counts['video'] or 'none'} | {counts['elapsed_s']}s"
        )
        if counts["manifest"]:
            print(f"  manifest: {counts['manifest']}")
        if counts["manifest_html"]:
            print(f"  contact sheet: {counts['manifest_html']}")
        print(f"  {counts['out_dir']}")
        return

    if args.command == "run":
        cfg = load_config(
            args.config,
            {
                "db_path": args.db,
                "previews_dir": args.previews,
                "include_archived": args.include_archived,
                "output_dir": args.output_dir,
                "track": args.track,
                "max_spread_deg": args.max_spread,
                "bucket_days": args.bucket_days,
                "frame_size": args.frame_size,
                "fps": args.fps,
                "sweep_start_yaw": args.sweep_start_yaw,
                "sweep_end_yaw": args.sweep_end_yaw,
            },
        )
        if not cfg.base_url or not cfg.api_key:
            raise SystemExit(
                "Immich server not configured — set IMMICH_BASE_URL and "
                "IMMICH_API_KEY (in .env) or [immich] in config.toml."
            )
        _print_scan_summary(
            scan.run_scan(
                cfg, args.person,
                refresh_assets=args.refresh_asset, refresh_all=args.refresh,
            )
        )
        pose_counts = pose.run_pose(cfg, args.person)
        print(
            f"Pose complete: {pose_counts['person']} — ok={pose_counts['ok']} "
            f"no_face={pose_counts['no_face']} too_small={pose_counts['too_small']}"
        )
        render.run_render(cfg, args.person)
