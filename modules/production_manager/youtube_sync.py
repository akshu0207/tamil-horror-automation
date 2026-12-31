"""Read-only YouTube sync, persistence and evidence-based audience report generation.

This service only reads channel data. Comment collection is optional because
YouTube API quota and comment availability vary. No write/publish methods exist.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any

from modules.production_manager.youtube_api import (
    YouTubeComment, get_authenticated_channel,
    get_public_video_statistics, get_video_analytics, list_channel_videos,
    list_video_comments,
)
from modules.production_manager.youtube_growth import build_channel_action_plan
from modules.production_manager.youtube_insights import (
    VideoMetrics, diagnose_video, summarize_comment_themes,
)


_DURATION = re.compile(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$")


def duration_seconds(value: str) -> int | None:
    match = _DURATION.match(value or "")
    if not match:
        return None
    hours, minutes, seconds = (int(part or 0) for part in match.groups())
    if not any(match.groups()):
        return None
    return hours * 3600 + minutes * 60 + seconds


def classify_format(duration: str) -> str:
    seconds = duration_seconds(duration)
    if seconds is None:
        return "unknown"
    # Duration is only a candidate signal; aspect ratio is not returned by this API.
    return "short_candidate" if seconds <= 180 else "long_candidate"


def _metric_row(report: dict[str, Any]) -> dict[str, Any]:
    headers = [item.get("name", "") for item in report.get("column_headers", [])]
    rows = report.get("rows") or []
    return dict(zip(headers, rows[0])) if rows else {}


def _number(value: Any, cast=float) -> float | int | None:
    if value is None or value == "":
        return None
    try:
        return cast(value)
    except (TypeError, ValueError):
        return None


class YouTubeSyncStore:
    """Persist read-only snapshots separately from production planning records."""

    def __init__(self, database: str | Path = "data/production.db") -> None:
        self.database = str(database)
        if self.database != ":memory:":
            Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS youtube_videos (
                video_id TEXT PRIMARY KEY, title TEXT NOT NULL, published_at TEXT NOT NULL,
                duration TEXT NOT NULL DEFAULT '', format TEXT NOT NULL,
                privacy_status TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS youtube_metric_snapshots (
                id INTEGER PRIMARY KEY, video_id TEXT NOT NULL REFERENCES youtube_videos(video_id) ON DELETE CASCADE,
                start_date TEXT NOT NULL, end_date TEXT NOT NULL, source TEXT NOT NULL,
                metrics_json TEXT NOT NULL, retrieved_at TEXT NOT NULL,
                UNIQUE(video_id, start_date, end_date, source)
            );
            CREATE TABLE IF NOT EXISTS youtube_comments (
                comment_id TEXT PRIMARY KEY, video_id TEXT NOT NULL REFERENCES youtube_videos(video_id) ON DELETE CASCADE,
                author TEXT NOT NULL, text TEXT NOT NULL, published_at TEXT NOT NULL,
                like_count INTEGER NOT NULL DEFAULT 0, parent_id TEXT
            );
            CREATE TABLE IF NOT EXISTS youtube_channel_reports (
                id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, report_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS youtube_sync_runs (
                id INTEGER PRIMARY KEY, channel_id TEXT NOT NULL, channel_title TEXT NOT NULL,
                started_at TEXT NOT NULL, completed_at TEXT NOT NULL, videos_synced INTEGER NOT NULL,
                comments_synced INTEGER NOT NULL, warnings_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_yt_comments_video ON youtube_comments(video_id);
            CREATE INDEX IF NOT EXISTS idx_yt_metrics_video ON youtube_metric_snapshots(video_id);
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def save_video(self, item: dict[str, Any]) -> None:
        with self._connect() as db:
            db.execute("""INSERT INTO youtube_videos(video_id,title,published_at,duration,format,privacy_status,updated_at)
                VALUES(?,?,?,?,?,?,?) ON CONFLICT(video_id) DO UPDATE SET title=excluded.title,
                published_at=excluded.published_at,duration=excluded.duration,format=excluded.format,
                privacy_status=excluded.privacy_status,updated_at=excluded.updated_at""",
                (item["video_id"], item.get("title", ""), item.get("published_at", ""),
                 item.get("duration", ""), item["format"], item.get("privacy_status", ""),
                 datetime.now(timezone.utc).isoformat()))

    def save_metrics(self, video_id: str, start_date: str, end_date: str, metrics: dict[str, Any]) -> None:
        with self._connect() as db:
            db.execute("""INSERT INTO youtube_metric_snapshots(video_id,start_date,end_date,source,metrics_json,retrieved_at)
                VALUES(?,?,?,?,?,?) ON CONFLICT(video_id,start_date,end_date,source)
                DO UPDATE SET metrics_json=excluded.metrics_json,retrieved_at=excluded.retrieved_at""",
                (video_id, start_date, end_date, metrics.get("source", "unknown"),
                 json.dumps(metrics, ensure_ascii=False, sort_keys=True),
                 datetime.now(timezone.utc).isoformat()))

    def save_comments(self, comments: list[YouTubeComment]) -> None:
        with self._connect() as db:
            db.executemany("""INSERT INTO youtube_comments(comment_id,video_id,author,text,published_at,like_count,parent_id)
                VALUES(?,?,?,?,?,?,?) ON CONFLICT(comment_id) DO UPDATE SET text=excluded.text,
                like_count=excluded.like_count""",
                [(c.comment_id,c.video_id,c.author,c.text,c.published_at,c.like_count,c.parent_id)
                 for c in comments if c.comment_id])

    def record_run(self, channel: dict[str, str], started: str, videos: int, comments: int, warnings: list[str]) -> None:
        with self._connect() as db:
            db.execute("""INSERT INTO youtube_sync_runs(channel_id,channel_title,started_at,completed_at,
                videos_synced,comments_synced,warnings_json) VALUES(?,?,?,?,?,?,?)""",
                (channel["channel_id"],channel.get("title",""),started,
                 datetime.now(timezone.utc).isoformat(),videos,comments,
                 json.dumps(warnings, ensure_ascii=False)))

    def load_peer_metrics(self, video_id: str, start_date: str, end_date: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("""SELECT v.format,m.metrics_json FROM youtube_videos v
                JOIN youtube_metric_snapshots m ON m.video_id=v.video_id
                WHERE v.video_id<>? AND m.start_date=? AND m.end_date=? AND m.source='YouTube Analytics API'""",
                (video_id,start_date,end_date)).fetchall()
        return [{"format": row["format"], **json.loads(row["metrics_json"])} for row in rows]

    def save_report(self, report: dict[str, Any]) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT INTO youtube_channel_reports(created_at, report_json) VALUES (?, ?)",
                (datetime.now(timezone.utc).isoformat(),
                 json.dumps(report, ensure_ascii=False, sort_keys=True)),
            )

    def dashboard_summary(self) -> dict[str, Any]:
        with self._connect() as db:
            video_count = db.execute("SELECT COUNT(*) FROM youtube_videos").fetchone()[0]
            comment_count = db.execute("SELECT COUNT(*) FROM youtube_comments").fetchone()[0]
            run = db.execute("SELECT * FROM youtube_sync_runs ORDER BY id DESC LIMIT 1").fetchone()
            report = db.execute("SELECT report_json FROM youtube_channel_reports ORDER BY id DESC LIMIT 1").fetchone()
        return {
            "videos_stored": video_count, "comments_stored": comment_count,
            "last_sync": dict(run) if run else None,
            "latest_report": json.loads(report["report_json"]) if report else None,
        }


class YouTubeSyncService:
    """Sync channel videos and analytics; optionally fetch recent public comments."""

    def __init__(
        self, youtube: Any, analytics: Any, *,
        comments_youtube: Any | None = None,
        store: YouTubeSyncStore | None = None,
    ) -> None:
        self.youtube = youtube
        self.analytics = analytics
        self.comments_youtube = comments_youtube
        self.store = store or YouTubeSyncStore()

    def sync(
        self, *, start_date: str, end_date: str,
        video_limit: int = 30, comment_video_limit: int = 5,
    ) -> dict[str, Any]:
        if video_limit < 1 or comment_video_limit < 0:
            raise ValueError("video_limit must be positive and comment_video_limit cannot be negative.")
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
        if start > end:
            raise ValueError("start_date must be on or before end_date.")

        started = datetime.now(timezone.utc).isoformat()
        channel = get_authenticated_channel(self.youtube)
        videos = list_channel_videos(self.youtube, channel["uploads_playlist_id"], limit=video_limit)
        public_stats = get_public_video_statistics(self.youtube, [v.video_id for v in videos])
        stats_by_id = {item["video_id"]: item for item in public_stats}
        warnings: list[str] = []
        comment_total = 0
        comment_reports: dict[str, dict[str, Any]] = {}
        metric_records: dict[str, dict[str, Any]] = {}
        video_records: dict[str, dict[str, Any]] = {}

        # First collect and persist every video and metric row. The second pass
        # then builds peer baselines from the full same-run cohort, not just
        # whichever videos happened to be visited earlier in playlist order.
        for index, video in enumerate(videos):
            stats = stats_by_id.get(video.video_id, {})
            fmt = classify_format(stats.get("duration", ""))
            video_record = {
                "video_id": video.video_id, "title": video.title,
                "published_at": video.published_at, "duration": stats.get("duration", ""),
                "format": fmt, "privacy_status": stats.get("privacy_status", ""),
            }
            video_records[video.video_id] = video_record
            self.store.save_video(video_record)

            try:
                report = get_video_analytics(self.analytics, video.video_id, start_date, end_date)
                values = _metric_row(report)
                analytics_metrics = {
                    "views": _number(values.get("views"), int),
                    "engaged_views": _number(values.get("engagedViews"), int),
                    "estimated_minutes_watched": _number(values.get("estimatedMinutesWatched")),
                    "average_view_duration_seconds": _number(values.get("averageViewDuration")),
                    "average_view_percentage": _number(values.get("averageViewPercentage")),
                    "likes": _number(values.get("likes"), int),
                    "comments": _number(values.get("comments"), int),
                    "shares": _number(values.get("shares"), int),
                    "subscribers_gained": _number(values.get("subscribersGained"), int),
                    "subscribers_lost": _number(values.get("subscribersLost"), int),
                    "source": "YouTube Analytics API",
                    "start_date": start_date, "end_date": end_date,
                }
                metric_records[video.video_id] = analytics_metrics
                self.store.save_metrics(video.video_id, start_date, end_date, analytics_metrics)
            except Exception as exc:
                warnings.append(f"Analytics unavailable for {video.video_id}: {exc}")

            if self.comments_youtube is not None and index < comment_video_limit:
                try:
                    comments = list_video_comments(self.comments_youtube, video.video_id)
                    self.store.save_comments(comments)
                    comment_total += len(comments)
                    comment_reports[video.video_id] = summarize_comment_themes(
                        comment.text for comment in comments
                    )
                except Exception as exc:
                    warnings.append(f"Public comments unavailable for {video.video_id}: {exc}")

        reports: list[dict[str, Any]] = []
        for video in videos:
            stats = stats_by_id.get(video.video_id, {})
            video_record = video_records[video.video_id]
            analytics_metrics = metric_records.get(video.video_id, {})
            fmt = video_record["format"]
            peer = [
                item for item in self.store.load_peer_metrics(video.video_id, start_date, end_date)
                if item.get("format") == fmt and item.get("average_view_percentage") is not None
            ]
            baseline = None
            if len(peer) >= 3:
                baseline = VideoMetrics(
                    video_id="format-matched-channel-median", format=fmt,
                    views=int(median([item.get("views") or 0 for item in peer])),
                    average_view_percentage=float(median([
                        item["average_view_percentage"] for item in peer
                    ])),
                )
            current = VideoMetrics(
                video_id=video.video_id, format=fmt,
                views=int(analytics_metrics.get("views") or stats.get("view_count", 0)),
                engaged_views=analytics_metrics.get("engaged_views"),
                average_view_percentage=analytics_metrics.get("average_view_percentage"),
                average_view_duration_seconds=analytics_metrics.get("average_view_duration_seconds"),
                likes=analytics_metrics.get("likes", stats.get("like_count")),
                comments=analytics_metrics.get("comments", stats.get("comment_count")),
                shares=analytics_metrics.get("shares"),
                subscribers_gained=analytics_metrics.get("subscribers_gained"),
            )
            diagnosis = diagnose_video(current, baseline)
            reports.append({
                "video": video_record, "public_statistics": stats,
                "analytics": analytics_metrics or None, "diagnosis": diagnosis.to_dict(),
                "baseline_videos": len(peer),
            })

        action_plan = build_channel_action_plan(reports, comment_reports)
        result = {
            "channel": channel, "date_range": {"start": start_date, "end": end_date},
            "videos_synced": len(videos), "comments_synced": comment_total,
            "video_reports": reports, "comment_reports": comment_reports, "action_plan": action_plan, "warnings": warnings,
            "limitations": [
                "Read-only sync; no uploads, replies, moderation or publishing.",
                "Impressions and CTR are not populated by this adapter; do not infer thumbnail performance from missing data.",
                "Analytics may be delayed by YouTube; public counters and owner analytics are distinct sources.",
                "Duration only suggests a Shorts candidate; aspect ratio must be confirmed before treating a video as a Short.",
                "Comment themes are keyword heuristics and require human review.",
            ],
        }
        self.store.save_report(result)
        self.store.record_run(channel, started, len(videos), comment_total, warnings)
        return result
