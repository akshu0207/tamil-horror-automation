"""Provider-neutral contracts for automated still-image generation.

Providers must be explicitly configured by the operator. This module does not
install models, contact hosted services, or spend credits.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class ImageGenerationRequest:
    """One deterministic image-generation task prepared by the AI Director."""

    asset_id: str
    prompt: str
    negative_prompt: str
    output_path: Path
    aspect_ratio: str = "9:16"
    reference_images: tuple[Path, ...] = ()
    metadata: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.asset_id.strip():
            raise ValueError("asset_id is required.")
        if not self.prompt.strip():
            raise ValueError("prompt is required.")
        if not self.negative_prompt.strip():
            raise ValueError("negative_prompt is required.")
        if self.aspect_ratio not in {"9:16", "16:9", "1:1", "4:5"}:
            raise ValueError("Unsupported aspect_ratio.")
        if Path(self.output_path) == Path("."):
            raise ValueError("output_path is required.")
        if any(not str(path).strip() or Path(path) == Path(".") for path in self.reference_images):
            raise ValueError("Reference image paths cannot be empty.")


@dataclass(frozen=True)
class ImageGenerationResult:
    """Auditable result; success means a validated image exists at output_path."""

    provider: str
    status: str
    output_path: Path | None = None
    provider_job_id: str | None = None
    message: str = ""
    metadata: dict[str, str] = field(default_factory=dict)

    @property
    def success(self) -> bool:
        return self.status == "completed" and self.output_path is not None


@runtime_checkable
class ImageGenerationProvider(Protocol):
    """Contract for local or hosted image-generation adapters."""

    provider_id: str

    def generate(self, request: ImageGenerationRequest) -> ImageGenerationResult:
        """Generate one image or return a clear, non-success status."""


class ImageProviderRegistry:
    """Explicit allow-list of image providers; no implicit network fallback."""

    def __init__(self) -> None:
        self._providers: dict[str, ImageGenerationProvider] = {}

    def register(self, provider: ImageGenerationProvider) -> None:
        provider_id = str(provider.provider_id).strip()
        if not provider_id:
            raise ValueError("Image provider must have a non-empty provider_id.")
        if provider_id in self._providers:
            raise ValueError(f"Image provider already registered: {provider_id}")
        self._providers[provider_id] = provider

    def get(self, provider_id: str) -> ImageGenerationProvider:
        try:
            return self._providers[provider_id]
        except KeyError as exc:
            available = ", ".join(sorted(self._providers)) or "none"
            raise KeyError(
                f"Unknown image provider '{provider_id}'. Registered providers: {available}"
            ) from exc

    @property
    def provider_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._providers))
