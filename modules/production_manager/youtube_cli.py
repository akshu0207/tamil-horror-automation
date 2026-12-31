"""Command-line entry point for an explicitly initiated, read-only YouTube sync."""
from __future__ import annotations

import argparse
import json
import os
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv

from modules.production_manager.youtube_api import (
    build_public_comments_service, build_readonly_services,
)
from modules.production_manager.youtube_sync import YouTubeSyncService, YouTubeSyncStore


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync YouTube channel analytics and public comments (read-only).")
    parser.add_argument("--start-date", help="Analytics start date, YYYY-MM-DD (default: 28-day window)")
    parser.add_argument("--end-date", help="Analytics end date, YYYY-MM-DD (default: yesterday)")
    parser.add_argument("--video-limit", type=int, default=30)
    parser.add_argument("--comments-limit", type=int, default=5,
                        help="Number of recent videos to inspect for public comments; 0 disables comments")
    parser.add_argument("--client-secrets", default="secrets/youtube-client-secret.json")
    parser.add_argument("--token-file", default="data/youtube-token.json")
    parser.add_argument("--database", default="data/production.db")
    parser.add_argument("--report", default="output/youtube/latest-sync.json")
    args = parser.parse_args()

    if args.video_limit < 1 or args.comments_limit < 0:
        parser.error("--video-limit must be positive and --comments-limit cannot be negative.")
    load_dotenv()
    youtube, analytics = build_readonly_services(args.client_secrets, args.token_file)
    comments_service = None
    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if api_key and args.comments_limit:
        comments_service = build_public_comments_service(api_key)

    default_end = date.today() - timedelta(days=1)
    default_start = default_end - timedelta(days=27)
    start_date = args.start_date or default_start.isoformat()
    end_date = args.end_date or default_end.isoformat()
    store = YouTubeSyncStore(args.database)
    result = YouTubeSyncService(
        youtube, analytics, comments_youtube=comments_service, store=store,
    ).sync(
        start_date=start_date, end_date=end_date,
        video_limit=args.video_limit, comment_video_limit=args.comments_limit,
    )
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Synced {result['videos_synced']} videos and {result['comments_synced']} comments.")
    print(f"Report: {report_path}")
    for warning in result["warnings"]:
        print(f"WARNING: {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
