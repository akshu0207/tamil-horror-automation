"""Typed production blueprint and explicit pending asset-rights requirements."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any
from uuid import uuid4


@dataclass(frozen=True)
class AssetRequirement:
    asset_key: str
    asset_type: str
    description: str
    required: bool = True
    character_id: str | None = None
    rights_status: str = "pending"

    def __post_init__(self) -> None:
        for name in ("asset_key", "asset_type", "description"):
            if not getattr(self, name).strip():
                raise ValueError(f"Asset requirement {name} cannot be empty.")
        if self.rights_status not in {"pending", "documented", "rejected"}:
            raise ValueError("Unsupported asset rights status.")


@dataclass(frozen=True)
class DialogueCue:
    sequence: int
    character: str
    text: str
    delivery: str
    timing_mode: str = "sequence_order_only"

    def __post_init__(self) -> None:
        if self.sequence < 1 or not self.character.strip() or not self.text.strip():
            raise ValueError("Dialogue cue needs a positive sequence, speaker, and text.")


@dataclass(frozen=True)
class ProductionShot:
    shot_number: int
    duration_seconds: float
    shot_type: str
    framing: str
    camera_movement: str
    visual_asset_keys: list[str]

    def __post_init__(self) -> None:
        if self.shot_number < 1 or self.duration_seconds <= 0:
            raise ValueError("Production shot number and duration must be positive.")
        if not self.visual_asset_keys:
            raise ValueError("Production shot must reference at least one visual asset key.")


@dataclass(frozen=True)
class ProductionScene:
    scene_number: int
    shots: list[ProductionShot]
    dialogue: list[DialogueCue]
    sound_cues: list[str]
    transition_out: str

    def __post_init__(self) -> None:
        if self.scene_number < 1 or not self.shots:
            raise ValueError("Production scene needs a positive number and at least one shot.")


@dataclass(frozen=True)
class ProductionBlueprint:
    episode_id: str
    screenplay_id: str
    direction_plan_id: str
    scenes: list[ProductionScene]
    asset_requirements: list[AssetRequirement]
    blueprint_id: str = field(default_factory=lambda: uuid4().hex)
    status: str = "planning"

    def __post_init__(self) -> None:
        if not all((self.episode_id.strip(), self.screenplay_id.strip(), self.direction_plan_id.strip())):
            raise ValueError("Blueprint must identify episode, screenplay, and direction plan.")
        if not self.scenes:
            raise ValueError("Production blueprint must contain scenes.")
        if self.status not in {"planning", "ready_for_asset_review", "blocked"}:
            raise ValueError("Unsupported production blueprint status.")

    @property
    def pending_asset_keys(self) -> list[str]:
        return [item.asset_key for item in self.asset_requirements if item.required and item.rights_status != "documented"]

    @property
    def ready_for_asset_review(self) -> bool:
        return not any(item.rights_status == "rejected" for item in self.asset_requirements)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
