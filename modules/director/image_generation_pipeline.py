"""Execute provider-neutral visual image jobs emitted by the AI Director.

This runner has no implicit provider, network access, or paid fallback. A concrete
image provider must be explicitly registered by the application entry point.
"""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from modules.director.image_provider import (
    ImageGenerationRequest,
    ImageGenerationResult,
    ImageProviderRegistry,
)


@dataclass(frozen=True)
class ImageJobOutcome:
    asset_id: str
    status: str
    output_path: str | None = None
    provider: str | None = None
    message: str = ""
    canonical_reference_path: str | None = None


@dataclass(frozen=True)
class ImagePipelineReport:
    provider_id: str
    completed: list[ImageJobOutcome]
    failed: list[ImageJobOutcome]
    skipped: list[ImageJobOutcome]
    manifest_path: str

    @property
    def success(self) -> bool:
        return not self.failed


class VisualImageGenerationPipeline:
    """Run image jobs from a visual-production brief with fail-closed validation."""

    PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

    def __init__(
        self,
        registry: ImageProviderRegistry,
        provider_id: str,
        *,
        project_root: str | Path = ".",
    ) -> None:
        self.registry = registry
        self.provider_id = provider_id
        self.project_root = Path(project_root).expanduser().resolve()

    @staticmethod
    def _safe_stem(asset_id: str) -> str:
        stem = re.sub(r"[^A-Za-z0-9_-]+", "-", asset_id).strip("-")
        if not stem:
            raise ValueError("Image asset ID cannot be converted to a safe filename.")
        return stem

    def _reference_paths(self, values: Any) -> tuple[Path, ...]:
        if not isinstance(values, list):
            raise ValueError("reference_images must be a list.")
        paths: list[Path] = []
        for value in values:
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Each reference image path must be a non-empty string.")
            path = Path(value).expanduser()
            resolved = path.resolve() if path.is_absolute() else (self.project_root / path).resolve()
            if not resolved.is_file():
                raise FileNotFoundError(f"Reference image does not exist: {value}")
            paths.append(resolved)
        return tuple(paths)

    def run(
        self,
        brief_path: str | Path,
        *,
        output_directory: str | Path | None = None,
    ) -> ImagePipelineReport:
        brief_file = Path(brief_path).expanduser().resolve()
        if not brief_file.is_file():
            raise FileNotFoundError(f"Visual production brief not found: {brief_file}")
        data = json.loads(brief_file.read_text(encoding="utf-8"))
        assets = data.get("assets")
        if not isinstance(assets, list):
            raise ValueError("Visual production brief must contain an assets list.")

        provider = self.registry.get(self.provider_id)
        output_root = (
            Path(output_directory).expanduser().resolve()
            if output_directory is not None
            else (brief_file.parent / "generated-images").resolve()
        )
        output_root.mkdir(parents=True, exist_ok=True)
        completed: list[ImageJobOutcome] = []
        failed: list[ImageJobOutcome] = []
        skipped: list[ImageJobOutcome] = []

        seen_asset_ids: set[str] = set()
        for item in assets:
            if not isinstance(item, dict):
                failed.append(ImageJobOutcome("unknown", "failed", message="Asset brief entry must be an object."))
                continue
            asset_id = str(item.get("asset_key", "")).strip()
            if not asset_id:
                failed.append(ImageJobOutcome("unknown", "failed", message="Asset brief is missing asset_key."))
                continue
            if asset_id in seen_asset_ids:
                failed.append(ImageJobOutcome(asset_id, "failed", message="Duplicate asset_key in visual production brief."))
                continue
            seen_asset_ids.add(asset_id)
            if item.get("asset_type") not in {"environment_visual", "character_visual"}:
                skipped.append(ImageJobOutcome(asset_id, "skipped", message="Unsupported visual asset type."))
                continue
            if item.get("status") != "prompt_ready":
                skipped.append(ImageJobOutcome(asset_id, "skipped", message="Asset prompt is not marked prompt_ready."))
                continue
            target = (output_root / (self._safe_stem(asset_id) + ".png")).resolve()
            if target.parent != output_root:
                failed.append(ImageJobOutcome(asset_id, "failed", message="Unsafe image output path."))
                continue
            try:
                references = self._reference_paths(item.get("reference_images", []))
                request = ImageGenerationRequest(
                    asset_id=asset_id,
                    prompt=str(item.get("prompt", "")),
                    negative_prompt=str(item.get("negative_prompt", "")),
                    output_path=target,
                    aspect_ratio=str(item.get("aspect_ratio", "9:16")),
                    reference_images=references,
                    metadata={
                        "episode_id": str(data.get("episode_id", "")),
                        "asset_type": str(item.get("asset_type", "")),
                        "character_id": str(item.get("character_id", "")),
                    },
                )
                result: ImageGenerationResult = provider.generate(request)
                if not result.success:
                    failed.append(ImageJobOutcome(
                        asset_id, result.status, provider=self.provider_id,
                        message=result.message or "Image provider did not complete the job.",
                    ))
                    continue
                actual = Path(result.output_path).expanduser().resolve()
                if actual != target:
                    failed.append(ImageJobOutcome(
                        asset_id, "failed", provider=self.provider_id,
                        message="Provider output path did not match the requested target.",
                    ))
                    continue
                if not actual.is_file() or actual.read_bytes()[:8] != self.PNG_SIGNATURE:
                    failed.append(ImageJobOutcome(
                        asset_id, "failed", provider=self.provider_id,
                        message="Provider output is missing or is not a valid PNG signature.",
                    ))
                    continue
                canonical_reference_path = None
                if item.get("asset_type") == "character_visual" and item.get("reference_generation_required") is True:
                    reference_job = item.get("reference_generation_job")
                    if not isinstance(reference_job, dict):
                        raise ValueError("Character reference generation job is missing.")
                    requested_reference = reference_job.get("output_path")
                    if not isinstance(requested_reference, str) or not requested_reference.strip():
                        raise ValueError("Character reference output_path is missing.")
                    reference_target = Path(requested_reference).expanduser()
                    if not reference_target.is_absolute():
                        reference_target = self.project_root / reference_target
                    reference_target = reference_target.resolve()
                    try:
                        reference_target.relative_to(self.project_root)
                    except ValueError as exc:
                        raise ValueError("Character reference output path escapes the project root.") from exc
                    if reference_target == actual:
                        raise ValueError("Character reference path cannot overwrite the generated asset path.")
                    if reference_target.exists():
                        raise FileExistsError(
                            f"Character master reference already exists; refusing to overwrite: {reference_target}"
                        )
                    reference_target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(actual, reference_target)
                    canonical_reference_path = str(reference_target)
                completed.append(ImageJobOutcome(
                    asset_id, "completed", str(actual), self.provider_id,
                    result.message, canonical_reference_path,
                ))
            except Exception as exc:
                # A single provider failure must not abort the remaining visual jobs.
                failed.append(ImageJobOutcome(
                    asset_id, "failed", provider=self.provider_id,
                    message=f"{type(exc).__name__}: {exc}",
                ))

        manifest = {
            "episode_id": data.get("episode_id"),
            "provider_id": self.provider_id,
            "completed": [asdict(item) for item in completed],
            "failed": [asdict(item) for item in failed],
            "skipped": [asdict(item) for item in skipped],
            "human_review_required": False,
            "rights_note": (
                "Technical image validation is not a licence determination. Apply the provider's "
                "verified commercial-use policy before using outputs in a monetized release."
            ),
        }
        manifest_path = output_root / "image-generation-manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return ImagePipelineReport(
            self.provider_id, completed, failed, skipped, str(manifest_path),
        )
