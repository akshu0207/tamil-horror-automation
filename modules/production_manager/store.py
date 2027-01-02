"""SQLite-backed production ledger for AI Director.

The ledger stores plans and observed production events. It never calls Google Flow,
spends credits, or publishes content; external actions require separate approval.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any


class ProductionStore:
    """Small local-first repository using only Python's standard library."""

    def __init__(self, database: str | Path = "data/production.db") -> None:
        self.database = str(database)
        if self.database != ":memory:":
            Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self) -> None:
        schema = """
        CREATE TABLE IF NOT EXISTS monthly_budgets (
            id INTEGER PRIMARY KEY,
            month TEXT NOT NULL UNIQUE,
            provider TEXT NOT NULL DEFAULT 'google_flow',
            credits_granted INTEGER NOT NULL CHECK (credits_granted >= 0),
            credits_expire_on TEXT,
            reserve_percent REAL NOT NULL DEFAULT 15 CHECK (reserve_percent >= 0 AND reserve_percent < 100),
            verified_at TEXT NOT NULL,
            notes TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS episodes (
            id INTEGER PRIMARY KEY,
            episode_key TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'planning',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS content_items (
            id INTEGER PRIMARY KEY,
            episode_id INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
            content_key TEXT NOT NULL UNIQUE,
            content_type TEXT NOT NULL CHECK (content_type IN ('short', 'compilation')),
            title TEXT NOT NULL,
            publish_date TEXT,
            status TEXT NOT NULL DEFAULT 'draft',
            source_footage_group TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS shots (
            id INTEGER PRIMARY KEY,
            episode_id INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
            shot_key TEXT NOT NULL UNIQUE,
            description TEXT NOT NULL,
            estimated_credits INTEGER NOT NULL CHECK (estimated_credits >= 0),
            status TEXT NOT NULL DEFAULT 'planned'
        );
        CREATE TABLE IF NOT EXISTS approvals (
            id INTEGER PRIMARY KEY,
            action_type TEXT NOT NULL,
            target_key TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'rejected')),
            decided_at TEXT,
            note TEXT NOT NULL DEFAULT '',
            UNIQUE(action_type, target_key)
        );
        CREATE TABLE IF NOT EXISTS generations (
            id INTEGER PRIMARY KEY,
            shot_id INTEGER NOT NULL REFERENCES shots(id),
            provider TEXT NOT NULL,
            credits_spent INTEGER NOT NULL CHECK (credits_spent >= 0),
            external_job_id TEXT,
            asset_path TEXT,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS footage_assets (
            id INTEGER PRIMARY KEY,
            episode_id INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
            asset_key TEXT NOT NULL UNIQUE,
            file_path TEXT NOT NULL,
            media_type TEXT NOT NULL,
            rights_status TEXT NOT NULL DEFAULT 'unverified',
            source_notes TEXT NOT NULL DEFAULT '',
            sha256 TEXT,
            file_size_bytes INTEGER,
            imported_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit_events (
            id INTEGER PRIMARY KEY,
            event_type TEXT NOT NULL,
            entity_key TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_content_episode ON content_items(episode_id);
        CREATE INDEX IF NOT EXISTS idx_shots_episode ON shots(episode_id);
        CREATE INDEX IF NOT EXISTS idx_generations_shot ON generations(shot_id);
        CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_events(created_at);
        """
        with self._connect() as db:
            db.executescript(schema)
            columns = {row['name'] for row in db.execute('PRAGMA table_info(footage_assets)')}
            if 'sha256' not in columns:
                db.execute('ALTER TABLE footage_assets ADD COLUMN sha256 TEXT')
            if 'file_size_bytes' not in columns:
                db.execute('ALTER TABLE footage_assets ADD COLUMN file_size_bytes INTEGER')
            # Migrate legacy manually-recorded provider labels to the active provider.
            db.execute("UPDATE monthly_budgets SET provider='google_flow' WHERE provider='kling'")

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def _audit(self, db: sqlite3.Connection, event_type: str, entity_key: str, payload: dict[str, Any]) -> None:
        db.execute(
            "INSERT INTO audit_events(event_type, entity_key, payload_json, created_at) VALUES (?, ?, ?, ?)",
            (event_type, entity_key, json.dumps(payload, ensure_ascii=False, sort_keys=True), self._now()),
        )

    def record_budget(
        self, month: str, credits_granted: int, *, credits_expire_on: date | str | None = None,
        reserve_percent: float = 15, verified: bool = False, notes: str = "",
    ) -> int:
        """Save an account-observed budget; callers must explicitly mark it verified."""
        if not verified:
            raise ValueError("Budget must be verified from the provider account before saving.")
        try:
            date.fromisoformat(month + "-01")
        except ValueError as exc:
            raise ValueError("month must use YYYY-MM format") from exc
        if credits_granted < 0 or not 0 <= reserve_percent < 100:
            raise ValueError("Invalid credit balance or reserve percentage.")
        expiry = credits_expire_on.isoformat() if isinstance(credits_expire_on, date) else credits_expire_on
        with self._connect() as db:
            db.execute(
                """INSERT INTO monthly_budgets(month, provider, credits_granted, credits_expire_on,
                   reserve_percent, verified_at, notes) VALUES (?, 'google_flow', ?, ?, ?, ?, ?)
                   ON CONFLICT(month) DO UPDATE SET provider='google_flow', credits_granted=excluded.credits_granted,
                   credits_expire_on=excluded.credits_expire_on, reserve_percent=excluded.reserve_percent,
                   verified_at=excluded.verified_at, notes=excluded.notes""",
                (month, credits_granted, expiry, reserve_percent, self._now(), notes),
            )
            self._audit(db, "budget_verified", month, {"credits_granted": credits_granted, "expiry": expiry})
            return int(db.execute("SELECT id FROM monthly_budgets WHERE month=?", (month,)).fetchone()["id"])

    def create_episode(self, episode_key: str, title: str, *, status: str = "planning") -> int:
        if not episode_key.strip() or not title.strip() or not status.strip():
            raise ValueError("episode_key, title and status are required.")
        with self._connect() as db:
            cur = db.execute(
                "INSERT INTO episodes(episode_key, title, status, created_at) VALUES (?, ?, ?, ?)",
                (episode_key, title, status, self._now()),
            )
            self._audit(db, "episode_created", episode_key, {"title": title, "status": status})
            return int(cur.lastrowid)

    def add_content_item(
        self, episode_id: int, content_key: str, content_type: str, title: str,
        *, source_footage_group: str, publish_date: date | str | None = None,
    ) -> int:
        if content_type not in {"short", "compilation"}:
            raise ValueError("content_type must be 'short' or 'compilation'.")
        if not source_footage_group.strip():
            raise ValueError("source_footage_group is required to link reused footage.")
        publish = publish_date.isoformat() if isinstance(publish_date, date) else publish_date
        with self._connect() as db:
            cur = db.execute(
                """INSERT INTO content_items(episode_id, content_key, content_type, title,
                   publish_date, source_footage_group, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (episode_id, content_key, content_type, title, publish, source_footage_group, self._now()),
            )
            self._audit(db, "content_item_added", content_key, {
                "episode_id": episode_id, "content_type": content_type,
                "source_footage_group": source_footage_group,
            })
            return int(cur.lastrowid)

    def add_shot(self, episode_id: int, shot_key: str, description: str, estimated_credits: int) -> int:
        if estimated_credits < 0:
            raise ValueError("estimated_credits cannot be negative.")
        with self._connect() as db:
            cur = db.execute(
                "INSERT INTO shots(episode_id, shot_key, description, estimated_credits) VALUES (?, ?, ?, ?)",
                (episode_id, shot_key, description, estimated_credits),
            )
            self._audit(db, "shot_planned", shot_key, {"estimated_credits": estimated_credits})
            return int(cur.lastrowid)

    def request_approval(self, action_type: str, target_key: str, note: str = "") -> int:
        if not action_type.strip() or not target_key.strip():
            raise ValueError("action_type and target_key are required.")
        with self._connect() as db:
            cur = db.execute(
                """INSERT INTO approvals(action_type, target_key, status, note)
                   VALUES (?, ?, 'pending', ?) ON CONFLICT(action_type, target_key)
                   DO UPDATE SET status='pending', decided_at=NULL, note=excluded.note""",
                (action_type, target_key, note),
            )
            row = db.execute(
                "SELECT id FROM approvals WHERE action_type=? AND target_key=?", (action_type, target_key)
            ).fetchone()
            self._audit(db, "approval_requested", target_key, {"action_type": action_type})
            return int(row["id"])

    def decide_approval(self, action_type: str, target_key: str, *, approved: bool, note: str = "") -> None:
        status = "approved" if approved else "rejected"
        with self._connect() as db:
            cur = db.execute(
                "UPDATE approvals SET status=?, decided_at=?, note=? WHERE action_type=? AND target_key=?",
                (status, self._now(), note, action_type, target_key),
            )
            if cur.rowcount != 1:
                raise KeyError(f"No approval request for {action_type}:{target_key}")
            self._audit(db, "approval_decided", target_key, {"action_type": action_type, "status": status})

    def approval_status(self, action_type: str, target_key: str) -> str | None:
        """Return the current approval state, or None when no request exists."""
        with self._connect() as db:
            row = db.execute(
                "SELECT status FROM approvals WHERE action_type=? AND target_key=?",
                (action_type, target_key),
            ).fetchone()
        return str(row["status"]) if row else None

    def record_generation(
        self, shot_key: str, *, provider: str, credits_spent: int,
        status: str, external_job_id: str | None = None, asset_path: str | None = None,
    ) -> int:
        """Record a generation only after a human-approved generation request."""
        if credits_spent < 0:
            raise ValueError("credits_spent cannot be negative.")
        with self._connect() as db:
            approval = db.execute(
                "SELECT status FROM approvals WHERE action_type='generate' AND target_key=?", (shot_key,)
            ).fetchone()
            if approval is None or approval["status"] != "approved":
                raise PermissionError("Generation requires an approved human approval record.")
            shot = db.execute("SELECT id FROM shots WHERE shot_key=?", (shot_key,)).fetchone()
            if shot is None:
                raise KeyError(f"Unknown shot: {shot_key}")
            cur = db.execute(
                """INSERT INTO generations(shot_id, provider, credits_spent, external_job_id,
                   asset_path, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (shot["id"], provider, credits_spent, external_job_id, asset_path, status, self._now()),
            )
            self._audit(db, "generation_recorded", shot_key, {
                "credits_spent": credits_spent, "provider": provider, "status": status,
            })
            return int(cur.lastrowid)

    def import_footage(
        self, episode_id: int, asset_key: str, file_path: str, media_type: str,
        *, rights_status: str = "unverified", source_notes: str = "",
        sha256: str | None = None, file_size_bytes: int | None = None,
    ) -> int:
        allowed_rights = {"unverified", "needs_review", "original", "licensed", "public_domain", "permission_granted"}
        if rights_status not in allowed_rights:
            raise ValueError(f"rights_status must be one of: {sorted(allowed_rights)}")
        if file_size_bytes is not None and file_size_bytes < 0:
            raise ValueError("file_size_bytes cannot be negative.")
        with self._connect() as db:
            cur = db.execute(
                """INSERT INTO footage_assets(episode_id, asset_key, file_path, media_type,
                   rights_status, source_notes, sha256, file_size_bytes, imported_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (episode_id, asset_key, file_path, media_type, rights_status, source_notes,
                 sha256, file_size_bytes, self._now()),
            )
            self._audit(db, "footage_imported", asset_key, {"rights_status": rights_status})
            return int(cur.lastrowid)

    def list_episodes(self, limit: int = 100) -> list[dict[str, Any]]:
        if limit < 1:
            raise ValueError("limit must be at least 1.")
        with self._connect() as db:
            rows = db.execute(
                "SELECT id, episode_key, title, status, created_at FROM episodes ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_content_items(self, limit: int = 100) -> list[dict[str, Any]]:
        if limit < 1:
            raise ValueError("limit must be at least 1.")
        with self._connect() as db:
            rows = db.execute(
                """SELECT c.id, c.content_key, c.content_type, c.title, c.publish_date,
                          c.status, c.source_footage_group, e.episode_key
                   FROM content_items c JOIN episodes e ON e.id=c.episode_id
                   ORDER BY c.publish_date, c.id LIMIT ?""",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_approvals(self, limit: int = 100) -> list[dict[str, Any]]:
        if limit < 1:
            raise ValueError("limit must be at least 1.")
        with self._connect() as db:
            rows = db.execute(
                "SELECT id, action_type, target_key, status, decided_at, note FROM approvals ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def dashboard_snapshot(self) -> dict[str, Any]:
        """Return compact, JSON-safe counts and recent activity for a future dashboard."""
        with self._connect() as db:
            counts = {}
            for table in ("episodes", "content_items", "shots", "approvals", "generations", "footage_assets"):
                counts[table] = int(db.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"])
            budget = db.execute(
                "SELECT month, provider, credits_granted, credits_expire_on, reserve_percent, verified_at FROM monthly_budgets ORDER BY month DESC LIMIT 1"
            ).fetchone()
            recent = db.execute(
                "SELECT event_type, entity_key, payload_json, created_at FROM audit_events ORDER BY id DESC LIMIT 10"
            ).fetchall()
            return {
                "counts": counts,
                "episodes": self.list_episodes(20),
                "content_schedule": self.list_content_items(50),
                "approvals": self.list_approvals(20),
                "latest_budget": dict(budget) if budget else None,
                "recent_events": [
                    {**dict(row), "payload": json.loads(row["payload_json"])} for row in recent
                ],
            }
