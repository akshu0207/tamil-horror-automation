"""Typed, provider-independent scene direction and shot-plan artefacts."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any
from uuid import uuid4


@dataclass(frozen=True)
class ShotPlan:
    number: int
    shot_type: str
    framing: str
    camera_movement: str
    subject: str
    purpose: str
    duration_seconds: float = 3.0

    def __post_init__(self) -> None:
        if self.number < 1 or self.duration_seconds <= 0:
            raise ValueError("Shot number and duration must be positive.")
        for name in ("shot_type", "framing", "camera_movement", "subject", "purpose"):
            if not getattr(self, name).strip():
                raise ValueError(f"Shot {name} cannot be empty.")


@dataclass(frozen=True)
class PerformanceCue:
    character: str
    blocking: str
    gesture: str
    facial_expression: str
    vocal_delivery: str = "natural"

    def __post_init__(self) -> None:
        for name in ("character", "blocking", "gesture", "facial_expression", "vocal_delivery"):
            if not getattr(self, name).strip():
                raise ValueError(f"Performance {name} cannot be empty.")


@dataclass(frozen=True)
class SceneDirection:
    scene_number: int
    location: str
    lighting: str
    atmosphere: str
    shots: list[ShotPlan]
    performances: list[PerformanceCue] = field(default_factory=list)
    sound_design: list[str] = field(default_factory=list)
    transition_out: str = "Cut"

    def __post_init__(self) -> None:
        if self.scene_number < 1:
            raise ValueError("Scene number must be positive.")
        for name in ("location", "lighting", "atmosphere", "transition_out"):
            if not getattr(self, name).strip():
                raise ValueError(f"Scene direction {name} cannot be empty.")
        if not self.shots:
            raise ValueError("A directed scene must contain at least one shot.")
        if any(not cue.strip() for cue in self.sound_design):
            raise ValueError("Sound-design cues cannot be empty.")


@dataclass(frozen=True)
class DirectionPlan:
    screenplay_id: str
    episode_id: str
    scenes: list[SceneDirection]
    plan_id: str = field(default_factory=lambda: uuid4().hex)
    director: str = "offline-direction-scaffold"

    def __post_init__(self) -> None:
        if not self.screenplay_id.strip() or not self.episode_id.strip():
            raise ValueError("Direction plan must identify its screenplay and episode.")
        if not self.scenes:
            raise ValueError("Direction plan must contain scenes.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
