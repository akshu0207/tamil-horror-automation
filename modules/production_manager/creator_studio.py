"""Creator-facing release review ledger.

The ledger stores the finished-video handoff and the user's final decision.
It does not generate, upload, schedule, or publish media.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class CreatorStudioStore:
    def __init__(self, database: str | Path = "data/production.db") -> None:
        self.database = str(database)
        if self.database != ":memory:":
            Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS release_reviews (
                    id INTEGER PRIMARY KEY,
                    content_key TEXT NOT NULL,
                    title TEXT NOT NULL,
                    video_path TEXT NOT NULL,
                    thumbnail_path TEXT,
                    description TEXT NOT NULL DEFAULT '',
                    rights_status TEXT NOT NULL DEFAULT 'unverified',
                    ai_checks_json TEXT NOT NULL DEFAULT '{}',
                    submitted_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending'
                        CHECK(status IN ('pending','approved','rejected')),
                    decision_at TEXT,
                    decision_note TEXT NOT NULL DEFAULT '',
                    youtube_video_id TEXT,
                    published_at TEXT
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_release_reviews_status ON release_reviews(status, submitted_at)")

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def submit(
        self, *, content_key: str, title: str, video_path: str,
        thumbnail_path: str = "", description: str = "",
        rights_status: str = "unverified", ai_checks: dict[str, Any] | None = None,
    ) -> int:
        if not content_key.strip() or not title.strip() or not video_path.strip():
            raise ValueError("content_key, title and video_path are required.")
        if rights_status not in {"unverified", "needs_review", "original", "licensed", "public_domain", "permission_granted"}:
            raise ValueError("Unsupported rights status.")
        video = Path(video_path).expanduser()
        if not video.is_file():
            raise FileNotFoundError(f"Finished video was not found: {video}")
        thumb = Path(thumbnail_path).expanduser() if thumbnail_path.strip() else None
        if thumb is not None and not thumb.is_file():
            raise FileNotFoundError(f"Thumbnail was not found: {thumb}")
        checks = ai_checks or {}
        if not isinstance(checks, dict):
            raise ValueError("ai_checks must be an object.")
        with self._connect() as db:
            cur = db.execute("""
                INSERT INTO release_reviews(
                    content_key,title,video_path,thumbnail_path,description,rights_status,
                    ai_checks_json,submitted_at,status
                ) VALUES(?,?,?,?,?,?,?,?, 'pending')
            """, (content_key.strip(), title.strip(), str(video.resolve()),
                  str(thumb.resolve()) if thumb else None, description,
                  rights_status, json.dumps(checks, ensure_ascii=False), self._now()))
            return int(cur.lastrowid)

    def list_reviews(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM release_reviews ORDER BY submitted_at DESC, id DESC LIMIT ?", (limit,)
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["ai_checks"] = json.loads(item.pop("ai_checks_json"))
            item["video_available"] = Path(item["video_path"]).is_file()
            item["thumbnail_available"] = bool(item["thumbnail_path"] and Path(item["thumbnail_path"]).is_file())
            result.append(item)
        return result

    def decide(self, review_id: int, *, approved: bool, note: str = "") -> None:
        if not isinstance(approved, bool):
            raise ValueError("approved must be true or false.")
        with self._connect() as db:
            row = db.execute("SELECT status FROM release_reviews WHERE id=?", (review_id,)).fetchone()
            if row is None:
                raise ValueError("Review item not found.")
            if row["status"] != "pending":
                raise ValueError("Only pending review items can receive a decision.")
            db.execute(
                "UPDATE release_reviews SET status=?, decision_at=?, decision_note=? WHERE id=?",
                ("approved" if approved else "rejected", self._now(), note.strip(), review_id),
            )

    def media_path(self, review_id: int, *, thumbnail: bool = False) -> Path:
        column = "thumbnail_path" if thumbnail else "video_path"
        with self._connect() as db:
            row = db.execute(f"SELECT {column} FROM release_reviews WHERE id=?", (review_id,)).fetchone()
        if row is None or not row[column]:
            raise FileNotFoundError("Review media not found.")
        path = Path(row[column]).resolve()
        if not path.is_file():
            raise FileNotFoundError("Review media file is missing.")
        return path
