"""SQLite-backed persistent memory for episode concepts and characters."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from modules.director.models import CharacterBlueprint, EpisodePitch


class DirectorMemory:
    """Store creative history locally without a cloud database or extra dependency."""

    def __init__(self, database_path: str | Path = "data/director_memory.sqlite3") -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS episodes (
                    episode_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    genre TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_episodes_created_at
                    ON episodes(created_at DESC);
                CREATE TABLE IF NOT EXISTS characters (
                    character_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                """
            )

    def save_pitch(self, pitch: EpisodePitch) -> None:
        payload = json.dumps(pitch.to_dict(), ensure_ascii=False)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO episodes (episode_id, title, genre, created_at, payload_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (pitch.episode_id, pitch.title, pitch.genre, pitch.created_at, payload),
            )

    def recent_pitches(self, limit: int = 20) -> list[EpisodePitch]:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload_json FROM episodes ORDER BY created_at DESC, rowid DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [EpisodePitch.from_dict(json.loads(row["payload_json"])) for row in rows]

    def title_exists(self, title: str) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT 1 FROM episodes WHERE title = ? COLLATE NOCASE LIMIT 1",
                (title.strip(),),
            ).fetchone()
        return row is not None

    def save_character(self, character: CharacterBlueprint) -> None:
        payload = json.dumps(character.to_dict(), ensure_ascii=False)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO characters (character_id, name, created_at, payload_json)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(character_id) DO UPDATE SET
                    name = excluded.name,
                    created_at = excluded.created_at,
                    payload_json = excluded.payload_json
                """,
                (character.character_id, character.name, character.created_at, payload),
            )

    def get_character(self, name: str) -> CharacterBlueprint | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM characters WHERE name = ? COLLATE NOCASE LIMIT 1",
                (name.strip(),),
            ).fetchone()
        return CharacterBlueprint.from_dict(json.loads(row["payload_json"])) if row else None

    def character_names(self) -> set[str]:
        with self._connect() as connection:
            rows = connection.execute("SELECT name FROM characters").fetchall()
        return {row["name"] for row in rows}
