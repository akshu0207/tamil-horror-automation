"""Load and validate canonical character profiles stored as JSON files."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from modules.director.models import CharacterBlueprint, EpisodePitch


DEFAULT_CHARACTER_DIRECTORY = Path(__file__).resolve().parents[2] / "config" / "characters"
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def resolve_character_reference_path(profile: "CharacterProfile", repository_root: str | Path | None = None) -> str | None:
    """Resolve the preferred canonical reference, with a committed Aathirai fallback."""
    root = Path(repository_root) if repository_root is not None else REPOSITORY_ROOT
    configured = profile.visual_reference.get("asset_path")
    candidates = [configured] if configured else []
    if profile.character_id == "aathirai":
        candidates.append("assets/characters/aathirai/reference-sheet.jpg")
    for candidate in candidates:
        if not candidate:
            continue
        path = Path(candidate)
        resolved = path if path.is_absolute() else root / path
        if resolved.is_file():
            return str(candidate).replace("\\\\", "/")
    return configured


@dataclass(frozen=True)
class CharacterProfile:
    """A validated, provider-independent character bible."""

    character_id: str
    canonical_name: str
    romanized_name: str
    nickname: str
    nickname_romanized: str
    nickname_origin: str
    age: int
    language: dict[str, Any]
    personality: dict[str, Any]
    visual_identity: dict[str, Any]
    performance_rules: tuple[str, ...]
    story_rules: dict[str, Any]
    visual_reference: dict[str, Any]
    production_status: dict[str, Any]

    def to_blueprint(self) -> CharacterBlueprint:
        """Convert this canonical bible into the Director's shared character model."""
        traits = list(self.personality.get("traits", []))
        for key in ("contradiction", "humour_style", "emotional_style", "fear_response"):
            value = self.personality.get(key)
            if value:
                traits.append(f"{key.replace('_', ' ').title()}: {value}")
        voice = self.language.get("voice_direction", "")
        dialogue = self.language.get("dialogue_style", "")
        visual = dict(self.visual_identity)
        visual["age_presentation"] = f"{self.age}-year-old; " + visual.get("age_presentation", "")
        visual["canonical_name"] = self.canonical_name
        visual["nickname"] = f"{self.nickname} ({self.nickname_romanized})"
        visual["performance_rules"] = list(self.performance_rules)
        return CharacterBlueprint(
            name=self.canonical_name,
            role="protagonist",
            visual_identity=json.dumps(visual, ensure_ascii=False, sort_keys=True),
            personality=traits,
            voice_notes=" ".join(part for part in (dialogue, voice) if part),
            backstory=(
                f"Recurring character {self.romanized_name}, affectionately called "
                f"{self.nickname} ({self.nickname_romanized}). "
                f"Nickname origin: {self.nickname_origin}"
            ),
            character_id=self.character_id,
        )

    def apply_to_episode(self, episode: EpisodePitch) -> EpisodePitch:
        """Replace the episode's lead with this canonical character, preserving its cast."""
        if not episode.characters:
            raise ValueError("Cannot apply a character profile to an episode without characters.")
        characters = [self.to_blueprint(), *episode.characters[1:]]
        return replace(episode, characters=characters)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CharacterProfile":
        required = (
            "character_id", "canonical_name", "romanized_name", "nickname",
            "nickname_romanized", "nickname_origin", "age", "personality",
            "visual_identity", "performance_rules", "story_rules",
            "visual_reference", "production_status",
        )
        missing = [key for key in required if key not in data]
        if missing:
            raise ValueError(f"Character profile is missing fields: {', '.join(missing)}")

        for key in ("character_id", "canonical_name", "romanized_name", "nickname", "nickname_origin"):
            if not isinstance(data[key], str) or not data[key].strip():
                raise ValueError(f"Character profile field '{key}' cannot be empty.")
        if not isinstance(data["age"], int) or data["age"] < 1:
            raise ValueError("Character age must be a positive integer.")
        if not isinstance(data["performance_rules"], list) or not data["performance_rules"]:
            raise ValueError("Character performance_rules must be a non-empty list.")
        for key in ("language", "personality", "visual_identity", "story_rules", "visual_reference", "production_status"):
            if not isinstance(data[key], dict):
                raise ValueError(f"Character profile field '{key}' must be an object.")
        return cls(
            character_id=data["character_id"],
            canonical_name=data["canonical_name"],
            romanized_name=data["romanized_name"],
            nickname=data["nickname"],
            nickname_romanized=data["nickname_romanized"],
            nickname_origin=data["nickname_origin"],
            age=data["age"],
            language=data["language"],
            personality=data["personality"],
            visual_identity=data["visual_identity"],
            performance_rules=tuple(data["performance_rules"]),
            story_rules=data["story_rules"],
            visual_reference=data["visual_reference"],
            production_status=data["production_status"],
        )


def load_character_profile(
    character_id: str,
    directory: str | Path = DEFAULT_CHARACTER_DIRECTORY,
) -> CharacterProfile:
    """Load a character by stable ID, without contacting an AI provider."""
    if not character_id or Path(character_id).name != character_id:
        raise ValueError("character_id must be a simple file-safe identifier.")
    path = Path(directory) / f"{character_id}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"No character profile found for '{character_id}'.") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Character profile '{character_id}' contains invalid JSON.") from exc
    if not isinstance(data, dict):
        raise ValueError("Character profile root must be a JSON object.")
    profile = CharacterProfile.from_dict(data)
    if profile.character_id != character_id:
        raise ValueError("Character profile ID does not match its filename.")
    return profile
