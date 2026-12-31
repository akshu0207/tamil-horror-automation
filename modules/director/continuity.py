"""Persistent fictional-world canon and continuity history.

This module is deliberately independent of any AI provider. It stores only fictional
creative data in the same lightweight SQLite database used by DirectorMemory.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

from modules.director.models import utc_now


@dataclass(frozen=True)
class WorldProfile:
    name: str
    premise: str
    rules: list[str] = field(default_factory=list)
    tone: str = ""
    world_id: str = field(default_factory=lambda: uuid4().hex)
    created_at: str = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        if not self.name.strip() or not self.premise.strip():
            raise ValueError("World name and premise cannot be empty.")
        if any(not rule.strip() for rule in self.rules):
            raise ValueError("World rules cannot contain empty entries.")


@dataclass(frozen=True)
class CanonicalCharacter:
    character_id: str
    world_id: str
    name: str
    role: str
    appearance: str
    personality: list[str] = field(default_factory=list)
    voice_identity: str = ""
    backstory: str = ""
    created_at: str = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        for key in ("character_id", "world_id", "name", "role", "appearance"):
            if not getattr(self, key).strip():
                raise ValueError(f"Character {key} cannot be empty.")


@dataclass(frozen=True)
class Relationship:
    world_id: str
    from_character_id: str
    to_character_id: str
    relationship_type: str
    description: str = ""
    status: str = "active"
    relationship_id: str = field(default_factory=lambda: uuid4().hex)
    updated_at: str = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        if self.from_character_id == self.to_character_id:
            raise ValueError("A character cannot have a relationship with itself.")
        if not self.relationship_type.strip():
            raise ValueError("Relationship type cannot be empty.")
        if self.status not in {"active", "strained", "ended", "unknown"}:
            raise ValueError("Unsupported relationship status.")


@dataclass(frozen=True)
class ContinuityEvent:
    world_id: str
    event_type: str
    summary: str
    episode_id: str
    character_ids: list[str] = field(default_factory=list)
    state_changes: dict[str, Any] = field(default_factory=dict)
    canonical: bool = False
    event_id: str = field(default_factory=lambda: uuid4().hex)
    occurred_at: str = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        for key in ("world_id", "event_type", "summary", "episode_id"):
            if not getattr(self, key).strip():
                raise ValueError(f"Event {key} cannot be empty.")


class ContinuityStore:
    """Append-only event history plus explicitly managed world-bible records."""

    def __init__(self, database_path: str | Path = "data/director_memory.sqlite3") -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS worlds (
                    world_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS canon_characters (
                    character_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL REFERENCES worlds(world_id),
                    name TEXT NOT NULL COLLATE NOCASE,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    UNIQUE(world_id, name)
                );
                CREATE TABLE IF NOT EXISTS relationships (
                    relationship_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL REFERENCES worlds(world_id),
                    from_character_id TEXT NOT NULL REFERENCES canon_characters(character_id),
                    to_character_id TEXT NOT NULL REFERENCES canon_characters(character_id),
                    updated_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS continuity_events (
                    event_id TEXT PRIMARY KEY,
                    world_id TEXT NOT NULL REFERENCES worlds(world_id),
                    episode_id TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    canonical INTEGER NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_continuity_events
                    ON continuity_events(world_id, canonical, occurred_at);
            """)

    @staticmethod
    def _json(value: Any) -> str:
        return json.dumps(asdict(value), ensure_ascii=False, sort_keys=True)

    def create_world(self, world: WorldProfile) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT INTO worlds VALUES (?, ?, ?, ?)",
                (world.world_id, world.name, world.created_at, self._json(world)),
            )

    def get_world(self, world_id: str) -> WorldProfile | None:
        with self._connect() as db:
            row = db.execute("SELECT payload_json FROM worlds WHERE world_id=?", (world_id,)).fetchone()
        return WorldProfile(**json.loads(row["payload_json"])) if row else None

    def list_worlds(self) -> list[WorldProfile]:
        with self._connect() as db:
            rows = db.execute("SELECT payload_json FROM worlds ORDER BY created_at, rowid").fetchall()
        return [WorldProfile(**json.loads(row["payload_json"])) for row in rows]

    def register_character(self, character: CanonicalCharacter) -> None:
        """Register identity once; changed identity requires a future explicit canon event."""
        if self.get_world(character.world_id) is None:
            raise ValueError("Character world does not exist.")
        payload = self._json(character)
        with self._connect() as db:
            existing = db.execute(
                "SELECT payload_json FROM canon_characters WHERE character_id=?",
                (character.character_id,),
            ).fetchone()
            if existing:
                if existing["payload_json"] != payload:
                    raise ValueError("Canonical character identity is immutable; record an explicit canon event.")
                return
            name_owner = db.execute(
                "SELECT character_id FROM canon_characters WHERE world_id=? AND name=? COLLATE NOCASE",
                (character.world_id, character.name),
            ).fetchone()
            if name_owner:
                raise ValueError("Character name already exists in this world.")
            db.execute(
                "INSERT INTO canon_characters VALUES (?, ?, ?, ?, ?)",
                (character.character_id, character.world_id, character.name,
                 character.created_at, payload),
            )

    def get_character(self, character_id: str) -> CanonicalCharacter | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT payload_json FROM canon_characters WHERE character_id=?", (character_id,)
            ).fetchone()
        return CanonicalCharacter(**json.loads(row["payload_json"])) if row else None

    def characters_in_world(self, world_id: str) -> list[CanonicalCharacter]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT payload_json FROM canon_characters WHERE world_id=? ORDER BY created_at, rowid",
                (world_id,),
            ).fetchall()
        return [CanonicalCharacter(**json.loads(row["payload_json"])) for row in rows]

    def save_relationship(self, relationship: Relationship) -> None:
        with self._connect() as db:
            for character_id in (relationship.from_character_id, relationship.to_character_id):
                row = db.execute(
                    "SELECT world_id FROM canon_characters WHERE character_id=?", (character_id,)
                ).fetchone()
                if row is None or row["world_id"] != relationship.world_id:
                    raise ValueError("Both relationship characters must belong to the specified world.")
            db.execute(
                """INSERT INTO relationships VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(relationship_id) DO UPDATE SET
                   updated_at=excluded.updated_at, payload_json=excluded.payload_json""",
                (relationship.relationship_id, relationship.world_id,
                 relationship.from_character_id, relationship.to_character_id,
                 relationship.updated_at, self._json(relationship)),
            )

    def relationships_in_world(self, world_id: str) -> list[Relationship]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT payload_json FROM relationships WHERE world_id=? ORDER BY updated_at, rowid",
                (world_id,),
            ).fetchall()
        return [Relationship(**json.loads(row["payload_json"])) for row in rows]

    def record_event(self, event: ContinuityEvent) -> None:
        """Append an event. Non-canonical proposals are retained but excluded from canon context."""
        with self._connect() as db:
            if db.execute("SELECT 1 FROM worlds WHERE world_id=?", (event.world_id,)).fetchone() is None:
                raise ValueError("Event world does not exist.")
            for character_id in event.character_ids:
                row = db.execute(
                    "SELECT world_id FROM canon_characters WHERE character_id=?", (character_id,)
                ).fetchone()
                if row is None or row["world_id"] != event.world_id:
                    raise ValueError("Event characters must belong to the event world.")
            db.execute(
                "INSERT INTO continuity_events VALUES (?, ?, ?, ?, ?, ?)",
                (event.event_id, event.world_id, event.episode_id, event.occurred_at,
                 int(event.canonical), self._json(event)),
            )

    def canonical_events(self, world_id: str, limit: int = 100) -> list[ContinuityEvent]:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        with self._connect() as db:
            rows = db.execute(
                """SELECT payload_json FROM continuity_events
                   WHERE world_id=? AND canonical=1
                   ORDER BY occurred_at DESC, rowid DESC LIMIT ?""",
                (world_id, limit),
            ).fetchall()
        return [ContinuityEvent(**json.loads(row["payload_json"])) for row in reversed(rows)]

    def build_context(self, world_id: str, event_limit: int = 30) -> str:
        """Return compact, deterministic canon context suitable for a generation prompt."""
        world = self.get_world(world_id)
        if world is None:
            raise ValueError("World does not exist.")
        characters = self.characters_in_world(world_id)
        relationships = self.relationships_in_world(world_id)
        events = self.canonical_events(world_id, event_limit)
        lines = [
            f"WORLD: {world.name}",
            f"PREMISE: {world.premise}",
            f"TONE: {world.tone or 'unspecified'}",
            "WORLD RULES:",
            *[f"- {rule}" for rule in world.rules],
            "CANONICAL CHARACTERS:",
        ]
        for character in characters:
            lines.append(
                f"- {character.name} [{character.role}]; appearance: {character.appearance}; "
                f"personality: {', '.join(character.personality)}; voice: {character.voice_identity}; "
                f"backstory: {character.backstory}"
            )
        lines.append("RELATIONSHIPS:")
        for relationship in relationships:
            left = self.get_character(relationship.from_character_id)
            right = self.get_character(relationship.to_character_id)
            if left and right:
                lines.append(
                    f"- {left.name} -> {right.name}: {relationship.relationship_type} "
                    f"({relationship.status}); {relationship.description}"
                )
        lines.append("CANONICAL EVENTS (oldest first):")
        for event in events:
            lines.append(f"- [{event.episode_id}] {event.event_type}: {event.summary}")
            if event.state_changes:
                lines.append(f"  state changes: {json.dumps(event.state_changes, ensure_ascii=False)}")
        lines.append(
            "CONTINUITY RULE: preserve all established identity and world facts. "
            "Change canon only when an explicit canonical event supports the change. "
            "Do not treat non-canonical proposals as established history."
        )
        return "\n".join(lines)
