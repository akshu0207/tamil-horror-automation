"""Episode-aware character universe planning with explicit canon approval.

The manager prepares review packets for new characters and reuses existing
canonical profiles. It never silently promotes an AI-generated description
into permanent character canon.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

from modules.director.models import CharacterBlueprint, EpisodePitch
from modules.director.character_profiles import DEFAULT_CHARACTER_DIRECTORY


def _normalise_name(value: str) -> str:
    return " ".join(value.casefold().split())


def _safe_id(value: str) -> str:
    candidate = re.sub(r"[^a-zA-Z0-9_-]+", "-", value.strip()).strip("-_").lower()
    if not candidate:
        raise ValueError("A character needs a stable, file-safe character_id.")
    return candidate[:80]


@dataclass(frozen=True)
class CharacterCastEntry:
    character_id: str
    name: str
    role: str
    category: str
    appearances: int
    canon_status: str
    review_required: bool


@dataclass(frozen=True)
class CharacterUniversePlan:
    episode_id: str
    episode_title: str
    entries: tuple[CharacterCastEntry, ...]

    def to_dict(self) -> dict:
        return {
            "episode_id": self.episode_id,
            "episode_title": self.episode_title,
            "entries": [asdict(entry) for entry in self.entries],
        }


class CharacterUniverseManager:
    """Classify an episode's cast and prepare safe, reviewable character drafts."""

    def __init__(self, character_directory: str | Path = DEFAULT_CHARACTER_DIRECTORY):
        self.character_directory = Path(character_directory)

    def _known_profile_ids(self) -> set[str]:
        if not self.character_directory.is_dir():
            return set()
        return {path.stem for path in self.character_directory.glob("*.json")}

    @staticmethod
    def _appearance_count(
        character: CharacterBlueprint,
        prior_episodes: Iterable[EpisodePitch],
    ) -> int:
        identity = character.character_id
        name = _normalise_name(character.name)
        count = 1
        for episode in prior_episodes:
            if any(
                item.character_id == identity or _normalise_name(item.name) == name
                for item in episode.characters
            ):
                count += 1
        return count

    @staticmethod
    def _category(role: str, appearances: int) -> str:
        role_key = role.casefold()
        if any(token in role_key for token in ("background", "extra", "crowd")):
            return "background_extra"
        if appearances > 1:
            return "main_recurring" if any(
                token in role_key for token in ("lead", "protagonist", "main")
            ) else "supporting_recurring"
        if any(token in role_key for token in ("lead", "protagonist", "main")):
            return "main_recurring"
        return "one_time"

    def plan_cast(
        self,
        episode: EpisodePitch,
        prior_episodes: Iterable[EpisodePitch] = (),
    ) -> CharacterUniversePlan:
        known = self._known_profile_ids()
        history = tuple(prior_episodes)
        entries = []
        seen: set[str] = set()
        for character in episode.characters:
            character_id = _safe_id(character.character_id)
            if character_id in seen:
                raise ValueError(f"Duplicate character ID in episode cast: {character_id}")
            seen.add(character_id)
            appearances = self._appearance_count(character, history)
            is_canon = character_id in known
            entries.append(CharacterCastEntry(
                character_id=character_id,
                name=character.name,
                role=character.role,
                category=self._category(character.role, appearances),
                appearances=appearances,
                canon_status="existing_canon" if is_canon else "awaiting_human_approval",
                review_required=not is_canon,
            ))
        return CharacterUniversePlan(episode.episode_id, episode.title, tuple(entries))

    def build_review_packet(
        self,
        episode: EpisodePitch,
        plan: CharacterUniversePlan | None = None,
    ) -> dict:
        """Create editable proposals; visual/voice fields remain explicitly unapproved."""
        plan = plan or self.plan_cast(episode)
        by_id = {item.character_id: item for item in plan.entries}
        proposals = []
        for character in episode.characters:
            entry = by_id[_safe_id(character.character_id)]
            if not entry.review_required:
                continue
            proposals.append({
                "character_id": entry.character_id,
                "canonical_name": character.name,
                "role": character.role,
                "universe_category": entry.category,
                "source_episode_id": episode.episode_id,
                "character_bible_draft": {
                    "visual_identity": character.visual_identity,
                    "personality": list(character.personality),
                    "voice_direction": character.voice_notes,
                    "backstory": character.backstory,
                },
                "visual_reference": {"status": "not_generated"},
                "voice_reference": {"status": "not_generated"},
                "approval": {
                    "status": "pending_human_review",
                    "approved_by": None,
                    "approved_at": None,
                },
                "instruction": (
                    "Review and complete the character bible, visual reference and voice identity. "
                    "Do not use this draft as canonical until a human approves it."
                ),
            })
        return {
            "schema_version": 1,
            "episode_id": episode.episode_id,
            "episode_title": episode.title,
            "plan": plan.to_dict(),
            "new_character_proposals": proposals,
        }

    def write_review_packet(
        self,
        episode: EpisodePitch,
        destination: str | Path,
    ) -> Path:
        target = Path(destination).expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        packet = self.build_review_packet(episode)
        target.write_text(
            json.dumps(packet, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return target
