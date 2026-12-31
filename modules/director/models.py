"""Typed creative artefacts produced and remembered by the Director."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


SUPPORTED_GENRES = (
    "horror",
    "mystery",
    "comedy",
    "fantasy",
    "science_fiction",
    "drama",
    "romance",
    "adventure",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class CharacterBlueprint:
    """A reusable character identity, independent of any one episode."""

    name: str
    role: str
    visual_identity: str
    personality: list[str] = field(default_factory=list)
    voice_notes: str = ""
    backstory: str = ""
    character_id: str = field(default_factory=lambda: uuid4().hex)
    created_at: str = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        for field_name in ("name", "role", "visual_identity"):
            if not getattr(self, field_name).strip():
                raise ValueError(f"Character {field_name} cannot be empty.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CharacterBlueprint":
        return cls(**data)


@dataclass(frozen=True)
class EpisodePitch:
    """A concept the Director can expand into a screenplay and production plan."""

    title: str
    genre: str
    logline: str
    premise: str
    characters: list[CharacterBlueprint]
    episode_id: str = field(default_factory=lambda: uuid4().hex)
    created_at: str = field(default_factory=utc_now)
    language: str = "ta"
    format: str = "short"

    def __post_init__(self) -> None:
        if not self.title.strip():
            raise ValueError("Episode title cannot be empty.")
        if self.genre not in SUPPORTED_GENRES:
            raise ValueError(f"Unsupported genre: {self.genre}")
        if not self.logline.strip() or not self.premise.strip():
            raise ValueError("Episode logline and premise cannot be empty.")
        if not self.characters:
            raise ValueError("An episode pitch must introduce at least one character.")

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EpisodePitch":
        values = dict(data)
        values["characters"] = [
            item if isinstance(item, CharacterBlueprint) else CharacterBlueprint.from_dict(item)
            for item in values.get("characters", [])
        ]
        return cls(**values)
