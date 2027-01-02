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
    """Resolve the canonical reference image, preferring the approved master."""
    root = Path(repository_root) if repository_root is not None else REPOSITORY_ROOT
    configured = profile.visual_reference.get("asset_path")
    candidates: list[str | None] = []
    if profile.character_id == "aathirai":
        candidates.append("assets/characters/aathirai/approved-master-reference.png")
    candidates.extend((configured, "assets/characters/aathirai/reference-sheet.jpg")
                      if profile.character_id == "aathirai"
                      else (configured,))
    seen: set[str] = set()
    for candidate in candidates:
        if not candidate:
            continue
        normalized = str(candidate).replace("\\\\", "/")
        if normalized in seen:
            continue
        seen.add(normalized)
        path = Path(normalized)
        resolved = path if path.is_absolute() else root / path
        if resolved.is_file():
            return normalized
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
            role=str(self.story_rules.get("role", "protagonist")),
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
    def from_blueprint(cls, character: CharacterBlueprint) -> "CharacterProfile":
        """Create a reusable character bible from an AI-generated cast member."""
        try:
            visual = json.loads(character.visual_identity)
            if not isinstance(visual, dict):
                raise ValueError("visual identity must be an object")
        except (json.JSONDecodeError, TypeError, ValueError):
            import re
            description = character.visual_identity
            visual = {"description": description}
            for field, pattern in (
                ("skin", r"((?:warm|medium|deep|light|dark)\s+(?:brown|tan|olive|fair)\s+skin)"),
                ("hair", r"((?:short|long|shoulder-length)\s+(?:black\s+)?(?:braid|hair|curly hair|wavy hair))"),
                ("face", r"((?:soft|oval|round|angular)\s+face)"),
                ("wardrobe", r"((?:rust-red|red|green|blue|indigo|black|white)\s+(?:cotton\s+)?(?:saree|sari|kurta|dress|shawl))"),
            ):
                match = re.search(pattern, description, re.I)
                if match:
                    visual[field] = match.group(1)
        description_text = str(visual.get("description", character.visual_identity))
        explicit_text = " ".join((str(character.role), description_text))
        import re
        tamil_age_word = "\\u0bb5\\u0baf\\u0ba4\\u0bc1"
        tamil_age = re.search(r"(\\d{1,2})\\s*" + re.escape(tamil_age_word), explicit_text)
        tamil_thirteen = "\\u0baa\\u0ba4\\u0bbf\\u0ba9\\u0bcd\\u0bae\\u0bc2\\u0ba9\\u0bcd\\u0bb1\\u0bc1"
        english_age = re.search(r"\\b(\\d{1,2})[- ]year[- ]old\\b", explicit_text, re.IGNORECASE)
        if tamil_age:
            age = int(tamil_age.group(1))
        elif tamil_thirteen in explicit_text:
            age = 13
        elif english_age:
            age = int(english_age.group(1))
        elif isinstance(visual.get("age"), int) and visual["age"] > 0:
            age = visual["age"]
        else:
            # Do not trust a stale age_presentation copied from an older profile.
            other_text = " ".join(
                str(value) for key, value in visual.items()
                if key != "age_presentation" and isinstance(value, str)
            )
            other_age = re.search(r"\\b(\\d{1,2})[- ]year[- ]old\\b", other_text, re.IGNORECASE)
            age = int(other_age.group(1)) if other_age else 25
        style = visual.get("style", "Cinematic 3D anime horror with natural human proportions.")
        description = character.visual_identity
        if age < 13:
            age_presentation = f"{age}-year-old child; preserve the exact age and child-appropriate appearance; never depict as an adult."
        elif age < 18:
            age_presentation = f"{age}-year-old adolescent; preserve the exact age and age-appropriate appearance; never age up."
        else:
            age_presentation = f"{age}-year-old adult; preserve the exact age and appearance; never age-shift."
        generation_prompt = (
            "Create an original reusable cinematic 3D anime character reference sheet in vertical 9:16. "
            f"Character: {character.name}. Role: {character.role}. Visual identity: {description}. "
            f"Personality: {', '.join(character.personality)}. Voice direction: {character.voice_notes}. "
            "Show a clear full-body design and consistent face details; natural anatomy, expressive "
            "restrained acting, detailed materials, grounded contemporary Tamil setting. "
            "This is an original character; do not resemble existing franchises or real people."
        )
        return cls(
            character_id=character.character_id,
            canonical_name=character.name,
            romanized_name=character.character_id,
            nickname=character.name,
            nickname_romanized=character.character_id,
            nickname_origin="Created autonomously by the AI Director for an original episode.",
            age=age,
            language={
                "primary": "Tamil",
                "dialogue_style": "Natural, character-specific contemporary spoken Tamil.",
                "voice_direction": character.voice_notes or "Expressive, emotionally grounded delivery.",
            },
            personality={
                "traits": list(character.personality),
                "role": character.role,
                "backstory": character.backstory,
            },
            visual_identity={
                **visual,
                "style": style,
                "description": description,
                "age_presentation": age_presentation,
            },
            performance_rules=(
                "Preserve face shape, skin tone, hair silhouette, body proportions and signature wardrobe.",
                "Use believable facial acting and natural body mechanics.",
                "Keep voice, behaviour and emotional reactions consistent across shots.",
            ),
            story_rules={
                "role": character.role,
                "backstory": character.backstory,
                "continuity": "Preserve established facts and relationships across appearances.",
                "originality": "Maintain an original design and story identity.",
            },
            visual_reference={
                "status": "pending_automatic_generation",
                "asset_path": f"output/assets/characters/{character.character_id}/reference.png",
                "generation_prompt": generation_prompt,
                "negative_prompt": "inconsistent face, changing hair or wardrobe, distorted anatomy, childlike proportions unless explicitly specified, text, watermark, copied franchise design",
            },
            production_status={
                "character_bible": "generated_by_director",
                "final_reference_image": "pending_automatic_generation",
                "voice_reference": "pending",
                "animation_provider": "not_locked",
                "location_and_backstory": "generated_from_episode_pitch",
            },
        )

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
    base = Path(directory)
    path = base / f"{character_id}.json"
    if not path.is_file():
        generated_path = base / "generated" / f"{character_id}.json"
        if generated_path.is_file():
            path = generated_path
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


def save_generated_character_profile(
    character: CharacterBlueprint,
    directory: str | Path = DEFAULT_CHARACTER_DIRECTORY / "generated",
) -> CharacterProfile:
    """Persist an AI-created character bible without a human approval gate."""
    if not character.character_id or Path(character.character_id).name != character.character_id or character.character_id in {".", ".."}:
        raise ValueError("Generated character_id must be a simple file-safe identifier.")
    profile = CharacterProfile.from_blueprint(character)
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    target = root / f"{profile.character_id}.json"
    target.write_text(
        json.dumps({
            "character_id": profile.character_id,
            "canonical_name": profile.canonical_name,
            "romanized_name": profile.romanized_name,
            "nickname": profile.nickname,
            "nickname_romanized": profile.nickname_romanized,
            "nickname_origin": profile.nickname_origin,
            "age": profile.age,
            "language": profile.language,
            "personality": profile.personality,
            "visual_identity": profile.visual_identity,
            "performance_rules": list(profile.performance_rules),
            "story_rules": profile.story_rules,
            "visual_reference": profile.visual_reference,
            "production_status": profile.production_status,
        }, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return profile
