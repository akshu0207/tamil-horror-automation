"""Provider-independent contracts for animation generation."""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable
from modules.director.character_profiles import CharacterProfile

@dataclass(frozen=True)
class AnimationRequest:
    """Validated inputs shared by animation providers."""
    episode_id: str
    profile: CharacterProfile
    scenes: tuple[dict[str, Any], ...]
    output_path: Path
    reference_image: str | None = None
    duration_seconds: int = 5
    character_profiles: dict[str, CharacterProfile] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.episode_id.strip():
            raise ValueError("episode_id is required.")
        if not self.scenes:
            raise ValueError("At least one scene is required.")
        if self.duration_seconds not in {5, 10}:
            raise ValueError("Animation duration must be 5 or 10 seconds.")
        if not str(self.output_path).strip() or Path(self.output_path) == Path("."):
            raise ValueError("output_path is required.")

@dataclass(frozen=True)
class AnimationJob:
    """Provider-neutral record describing a submitted or prepared job."""
    job_id: str
    provider: str
    status: str
    artifact_path: Path | None = None
    message: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

@runtime_checkable
class AnimationProvider(Protocol):
    """Contract implemented by manual and future remote animation providers."""
    provider_id: str
    def submit(self, request: AnimationRequest) -> AnimationJob:
        """Prepare or submit an animation request."""
    def get_status(self, job_id: str) -> AnimationJob:
        """Return the latest known status for a provider job."""
    def download(self, job_id: str, destination: str | Path) -> Path:
        """Download a completed video artifact when supported."""
