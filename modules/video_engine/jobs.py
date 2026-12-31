"""Local SQLite job history and guarded lifecycle transitions for animation work."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


JOB_STATUSES = {
    "draft",
    "awaiting_approval",
    "queued",
    "running",
    "awaiting_manual_generation",
    "completed",
    "failed",
    "cancelled",
}

_ALLOWED_TRANSITIONS = {
    "draft": {"awaiting_approval", "cancelled"},
    "awaiting_approval": {"queued", "cancelled"},
    "queued": {"running", "failed", "cancelled"},
    "running": {"completed", "failed", "cancelled"},
    "awaiting_manual_generation": {"completed", "failed", "cancelled"},
    "completed": set(),
    "failed": set(),
    "cancelled": set(),
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class AnimationJobRecord:
    """Persistent, provider-neutral animation job metadata."""

    job_id: str
    episode_id: str
    provider: str
    status: str
    created_at: str
    updated_at: str
    artifact_path: str | None = None
    message: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class AnimationJobStore:
    """Persist job history in SQLite; no cloud service or extra dependency."""

    def __init__(self, database_path: str | Path = "data/animation_jobs.sqlite3") -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS animation_jobs (
                    job_id TEXT PRIMARY KEY,
                    episode_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    artifact_path TEXT,
                    message TEXT NOT NULL DEFAULT '',
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_animation_jobs_updated "
                "ON animation_jobs(updated_at DESC)"
            )

    @staticmethod
    def _validate_identity(job_id: str, episode_id: str, provider: str) -> None:
        for field_name, value in (
            ("job_id", job_id), ("episode_id", episode_id), ("provider", provider)
        ):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} is required.")

    @staticmethod
    def _record(row: sqlite3.Row) -> AnimationJobRecord:
        return AnimationJobRecord(
            job_id=row["job_id"],
            episode_id=row["episode_id"],
            provider=row["provider"],
            status=row["status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            artifact_path=row["artifact_path"],
            message=row["message"],
            metadata=json.loads(row["metadata_json"]),
        )

    def create_job(
        self,
        *,
        job_id: str,
        episode_id: str,
        provider: str,
        status: str = "draft",
        artifact_path: str | Path | None = None,
        message: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> AnimationJobRecord:
        self._validate_identity(job_id, episode_id, provider)
        if status not in JOB_STATUSES:
            raise ValueError(f"Unsupported animation job status: {status}")
        if not isinstance(message, str):
            raise ValueError("message must be a string.")
        details = dict(metadata or {})
        metadata_json = json.dumps(details, ensure_ascii=False, sort_keys=True)
        timestamp = _now()
        artifact = str(artifact_path) if artifact_path is not None else None
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO animation_jobs
                    (job_id, episode_id, provider, status, created_at, updated_at,
                     artifact_path, message, metadata_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (job_id, episode_id, provider, status, timestamp, timestamp,
                 artifact, message, metadata_json),
            )
            row = connection.execute(
                "SELECT * FROM animation_jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
        return self._record(row)

    def get_job(self, job_id: str) -> AnimationJobRecord:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM animation_jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
        if row is None:
            raise KeyError(f"Unknown animation job: {job_id}")
        return self._record(row)

    def list_jobs(self, *, episode_id: str | None = None, limit: int = 50) -> list[AnimationJobRecord]:
        if limit < 1:
            raise ValueError("limit must be at least 1.")
        query = "SELECT * FROM animation_jobs"
        parameters: tuple[Any, ...] = ()
        if episode_id is not None:
            query += " WHERE episode_id = ?"
            parameters = (episode_id,)
        query += " ORDER BY updated_at DESC, rowid DESC LIMIT ?"
        parameters += (limit,)
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [self._record(row) for row in rows]

    def transition(
        self,
        job_id: str,
        status: str,
        *,
        message: str | None = None,
        artifact_path: str | Path | None = None,
        metadata_updates: dict[str, Any] | None = None,
    ) -> AnimationJobRecord:
        if status not in JOB_STATUSES:
            raise ValueError(f"Unsupported animation job status: {status}")
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM animation_jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Unknown animation job: {job_id}")
            current = row["status"]
            if status != current and status not in _ALLOWED_TRANSITIONS[current]:
                raise ValueError(f"Invalid animation job transition: {current} -> {status}")
            metadata = json.loads(row["metadata_json"])
            metadata.update(metadata_updates or {})
            next_message = row["message"] if message is None else message
            next_artifact = (
                str(artifact_path) if artifact_path is not None else row["artifact_path"]
            )
            connection.execute(
                """
                UPDATE animation_jobs
                SET status = ?, updated_at = ?, artifact_path = ?, message = ?,
                    metadata_json = ?
                WHERE job_id = ?
                """,
                (status, _now(), next_artifact, next_message,
                 json.dumps(metadata, ensure_ascii=False, sort_keys=True), job_id),
            )
            updated = connection.execute(
                "SELECT * FROM animation_jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
        return self._record(updated)
