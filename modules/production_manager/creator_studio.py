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

from modules.production_manager.policy_gate import validate_upload_policy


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
                    youtube_watch_url TEXT,
                    published_at TEXT,
                    publish_status TEXT NOT NULL DEFAULT 'not_queued',
                    publish_error TEXT NOT NULL DEFAULT '',
                    upload_started_at TEXT,
                    uploaded_at TEXT
                )
            """)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(release_reviews)")}
            migrations = {
                "publish_status": "TEXT NOT NULL DEFAULT 'not_queued'",
                "publish_error": "TEXT NOT NULL DEFAULT ''",
                "upload_started_at": "TEXT",
                "uploaded_at": "TEXT",
                "youtube_watch_url": "TEXT",
            }
            for name, definition in migrations.items():
                if name not in columns:
                    db.execute(f"ALTER TABLE release_reviews ADD COLUMN {name} {definition}")
            db.execute("CREATE INDEX IF NOT EXISTS idx_release_reviews_status ON release_reviews(status, submitted_at)")
            db.execute("""
                CREATE TABLE IF NOT EXISTS review_rework_requests (
                    id INTEGER PRIMARY KEY,
                    review_id INTEGER NOT NULL REFERENCES release_reviews(id),
                    feedback TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'queued'
                        CHECK(status IN ('queued','in_progress','completed','failed')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    result_review_id INTEGER,
                    error TEXT NOT NULL DEFAULT ''
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_review_rework_status ON review_rework_requests(status, created_at)")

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

    def submit_once(self, **kwargs: Any) -> int:
        """Submit a finished video once, even if the finalizer is safely rerun."""
        content_key = str(kwargs.get("content_key", "")).strip()
        video_path = str(Path(str(kwargs.get("video_path", ""))).expanduser().resolve())
        if not content_key or not video_path:
            raise ValueError("content_key and video_path are required.")
        with self._connect() as db:
            row = db.execute(
                """SELECT id FROM release_reviews
                   WHERE content_key=? AND video_path=? ORDER BY id LIMIT 1""",
                (content_key, video_path),
            ).fetchone()
        if row is not None:
            return int(row["id"])
        kwargs["video_path"] = video_path
        return self.submit(**kwargs)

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

    def decide(self, review_id: int, *, approved: bool, note: str = "", policy_review: dict[str, Any] | None = None, rights_status: str | None = None, rights_evidence_note: str = "") -> None:
        if not isinstance(approved, bool):
            raise ValueError("approved must be true or false.")
        if approved:
            if not isinstance(policy_review, dict):
                raise ValueError("Approval requires the completed YouTube policy checklist.")
            checks_for_validation = policy_review.get("checks")
            made_for_kids = checks_for_validation.get("made_for_kids") if isinstance(checks_for_validation, dict) else None
            if rights_status not in {"original", "licensed", "public_domain", "permission_granted"}:
                raise ValueError("Approval requires an explicit source-rights classification.")
            if len(rights_evidence_note.strip()) < 12:
                raise ValueError("Approval requires a short note identifying the rights evidence reviewed.")
            if policy_review.get("rights_evidence_note") != rights_evidence_note.strip():
                raise ValueError("Rights evidence note must be included in the policy review record.")
            validate_upload_policy({
                "title": "reviewed", "description": "reviewed",
                "made_for_kids": made_for_kids, "policy_review": policy_review,
            })
        with self._connect() as db:
            row = db.execute("SELECT status, rights_status, ai_checks_json FROM release_reviews WHERE id=?", (review_id,)).fetchone()
            if row is None:
                raise ValueError("Review item not found.")
            if row["status"] != "pending":
                raise ValueError("Only pending review items can receive a decision.")
            if approved and rights_status not in {"original", "licensed", "public_domain", "permission_granted"}:
                raise ValueError("Approval blocked: source rights must be reviewed and classified before upload.")
            checks = json.loads(row["ai_checks_json"] or "{}")
            if approved:
                checks["policy_review"] = policy_review
            db.execute(
                "UPDATE release_reviews SET status=?, decision_at=?, decision_note=?, ai_checks_json=?, publish_status=?, rights_status=COALESCE(?, rights_status) WHERE id=?",
                ("approved" if approved else "rejected", self._now(), note.strip(),
                 json.dumps(checks, ensure_ascii=False), "queued" if approved else "not_queued",
                 rights_status if approved else None, review_id),
            )


    def get_review(self, review_id: int) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute("SELECT * FROM release_reviews WHERE id=?", (review_id,)).fetchone()
        if row is None:
            raise ValueError("Review item not found.")
        item = dict(row)
        item["ai_checks"] = json.loads(item.pop("ai_checks_json"))
        item["video_available"] = Path(item["video_path"]).is_file()
        return item

    def set_publish_status(
        self, review_id: int, *, status: str, error: str = "",
        youtube_video_id: str | None = None, youtube_watch_url: str | None = None,
    ) -> None:
        allowed = {"queued", "uploading", "awaiting_setup", "uploaded", "failed"}
        if status not in allowed:
            raise ValueError(f"Unsupported publishing status: {status}")
        now = self._now()
        with self._connect() as db:
            row = db.execute("SELECT status FROM release_reviews WHERE id=?", (review_id,)).fetchone()
            if row is None:
                raise ValueError("Review item not found.")
            if status != "failed" and row["status"] != "approved":
                raise ValueError("Only approved reviews can enter the upload workflow.")
            db.execute(
                """UPDATE release_reviews SET publish_status=?, publish_error=?,
                   upload_started_at=CASE WHEN ?='uploading' THEN ? ELSE upload_started_at END,
                   uploaded_at=CASE WHEN ?='uploaded' THEN ? ELSE uploaded_at END,
                   youtube_video_id=COALESCE(?, youtube_video_id),
                   youtube_watch_url=COALESCE(?, youtube_watch_url)
                   WHERE id=?""",
                (status, error.strip(), status, now, status, now,
                 youtube_video_id, youtube_watch_url, review_id),
            )

    def request_rework(self, review_id: int, *, feedback: str) -> int:
        """Queue creator feedback for a rejected final video.

        The queue is durable and deliberately does not mark the old review as
        approved or publish it. A production worker must claim and execute the
        request, then submit the newly rendered complete video as a new review.
        """
        note = feedback.strip()
        if not note:
            raise ValueError("Rework feedback is required.")
        with self._connect() as db:
            row = db.execute(
                "SELECT status FROM release_reviews WHERE id=?", (review_id,)
            ).fetchone()
            if row is None:
                raise ValueError("Review item not found.")
            if row["status"] != "rejected":
                raise ValueError("Rework can only be requested for a rejected video.")
            active = db.execute(
                """SELECT id FROM review_rework_requests
                   WHERE review_id=? AND status IN ('queued','in_progress')
                   ORDER BY id DESC LIMIT 1""", (review_id,)
            ).fetchone()
            if active is not None:
                raise ValueError("A rework request is already active for this rejected video.")
            now = self._now()
            cur = db.execute(
                """INSERT INTO review_rework_requests
                   (review_id, feedback, status, created_at, updated_at)
                   VALUES (?, ?, 'queued', ?, ?)""",
                (review_id, note, now, now),
            )
            return int(cur.lastrowid)

    def list_rework_requests(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT q.*, r.content_key, r.title, r.video_path
                   FROM review_rework_requests q
                   JOIN release_reviews r ON r.id=q.review_id
                   ORDER BY q.created_at DESC, q.id DESC LIMIT ?""", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]

    def claim_rework(self, request_id: int) -> dict[str, Any]:
        """Atomically move a queued rework request to in_progress."""
        with self._connect() as db:
            row = db.execute(
                """SELECT q.*, r.content_key, r.title, r.video_path
                   FROM review_rework_requests q
                   JOIN release_reviews r ON r.id=q.review_id
                   WHERE q.id=?""", (request_id,)
            ).fetchone()
            if row is None:
                raise ValueError("Rework request not found.")
            if row["status"] != "queued":
                raise ValueError("Only queued rework requests can be claimed.")
            db.execute(
                "UPDATE review_rework_requests SET status='in_progress', updated_at=? WHERE id=?",
                (self._now(), request_id),
            )
            return dict(row)

    def finish_rework(self, request_id: int, *, result_review_id: int | None = None,
                      error: str = "") -> None:
        """Record worker outcome; a successful result must be a new pending review."""
        with self._connect() as db:
            row = db.execute(
                "SELECT status FROM review_rework_requests WHERE id=?", (request_id,)
            ).fetchone()
            if row is None:
                raise ValueError("Rework request not found.")
            if row["status"] != "in_progress":
                raise ValueError("Only in-progress rework requests can be completed.")
            if result_review_id is not None:
                result = db.execute(
                    "SELECT status FROM release_reviews WHERE id=?", (result_review_id,)
                ).fetchone()
                if result is None or result["status"] != "pending":
                    raise ValueError("Rework result must point to a new pending review.")
            status = "failed" if error.strip() else "completed"
            db.execute(
                """UPDATE review_rework_requests
                   SET status=?, updated_at=?, result_review_id=?, error=? WHERE id=?""",
                (status, self._now(), result_review_id, error.strip(), request_id),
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
