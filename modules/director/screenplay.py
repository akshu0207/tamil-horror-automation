"""Structured screenplay artefacts for the model-independent Director."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any
from modules.director.tamil_integrity import normalize_tamil_text
from uuid import uuid4

from modules.director.models import EpisodePitch, utc_now


@dataclass(frozen=True)
class DialogueLine:
    character: str
    text: str
    delivery: str = "natural"

    def __post_init__(self) -> None:
        if not self.character.strip() or not self.text.strip():
            raise ValueError("Dialogue character and text cannot be empty.")
        # NFC is canonical Unicode normalization, not translation or rewriting.
        object.__setattr__(self, "text", normalize_tamil_text(self.text))


@dataclass(frozen=True)
class ScreenplayScene:
    number: int
    heading: str
    visual_action: str
    emotional_beat: str
    camera_direction: str
    sound_cues: list[str] = field(default_factory=list)
    dialogue: list[DialogueLine] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.number < 1:
            raise ValueError("Scene number must be positive.")
        for field_name in ("heading", "visual_action", "emotional_beat", "camera_direction"):
            if not getattr(self, field_name).strip():
                raise ValueError(f"Scene {field_name} cannot be empty.")


@dataclass(frozen=True)
class Screenplay:
    episode_id: str
    title: str
    genre: str
    language: str
    hook: str
    scenes: list[ScreenplayScene]
    ending: str
    screenplay_id: str = field(default_factory=lambda: uuid4().hex)
    created_at: str = field(default_factory=utc_now)
    version: int = 1
    next_week_teaser: str = ""

    def __post_init__(self) -> None:
        if not self.episode_id.strip() or not self.title.strip():
            raise ValueError("Screenplay must reference an episode and have a title.")
        if not self.hook.strip() or not self.ending.strip():
            raise ValueError("Screenplay hook and ending cannot be empty.")
        if not self.scenes:
            raise ValueError("Screenplay must contain at least one scene.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Screenplay":
        values = dict(data)
        values["scenes"] = [
            scene if isinstance(scene, ScreenplayScene) else ScreenplayScene(
                **{**scene, "dialogue": [
                    line if isinstance(line, DialogueLine) else DialogueLine(**line)
                    for line in scene.get("dialogue", [])
                ]}
            )
            for scene in values.get("scenes", [])
        ]
        return cls(**values)
