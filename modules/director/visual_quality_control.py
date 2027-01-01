"""Deterministic visual quality checks for locally generated production images.

This module deliberately does not claim to recognize character identity or
hairstyles. Those semantic checks require a vision model and are reported as
not_assessed until such a provider is configured.
"""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter, ImageStat


IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
REFERENCE_DIR_NAMES = {"character-references", "benchmark-frames"}


@dataclass(frozen=True)
class VisualAssetFinding:
    path: str
    status: str
    width: int | None
    height: int | None
    brightness: float | None
    sharpness: float | None
    duplicate_of: str | None
    issues: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class VisualQualityReport:
    status: str
    checked_count: int
    passed_count: int
    flagged_count: int
    findings: tuple[VisualAssetFinding, ...]
    semantic_identity_status: str = "not_assessed"
    semantic_identity_note: str = (
        "Face, hairstyle, outfit and braid identity require a vision-capable "
        "semantic reviewer; pixel statistics cannot verify character identity."
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "checked_count": self.checked_count,
            "passed_count": self.passed_count,
            "flagged_count": self.flagged_count,
            "findings": [item.to_dict() for item in self.findings],
            "semantic_identity_status": self.semantic_identity_status,
            "semantic_identity_note": self.semantic_identity_note,
        }


def _difference_hash(image: Image.Image) -> str:
    sample = image.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    pixels = list(sample.getdata())
    bits = []
    for row in range(8):
        for col in range(8):
            offset = row * 9 + col
            bits.append("1" if pixels[offset] > pixels[offset + 1] else "0")
    return hex(int("".join(bits), 2))[2:].zfill(16)


def _hash_distance(left: str, right: str) -> int:
    return (int(left, 16) ^ int(right, 16)).bit_count()


def inspect_visual_assets(
    paths: list[str | Path] | tuple[str | Path, ...],
    *,
    expected_aspect_ratio: float = 9 / 16,
    aspect_tolerance: float = 0.035,
    minimum_width: int = 480,
    minimum_height: int = 800,
    minimum_brightness: float = 18.0,
    maximum_brightness: float = 242.0,
    minimum_sharpness: float = 2.0,
    duplicate_distance: int = 3,
) -> VisualQualityReport:
    """Inspect image integrity, dimensions, exposure, sharpness and duplicates."""
    if expected_aspect_ratio <= 0 or aspect_tolerance < 0:
        raise ValueError("Aspect ratio must be positive and tolerance non-negative.")
    findings: list[VisualAssetFinding] = []
    hashes: list[tuple[str, str]] = []

    for item in paths:
        path = Path(item)
        issues: list[str] = []
        width = height = None
        brightness = sharpness = None
        duplicate_of = None
        try:
            with Image.open(path) as source:
                source.verify()
            with Image.open(path) as source:
                image = source.convert("RGB")
                width, height = image.size
                brightness = round(sum(ImageStat.Stat(image.convert("L")).mean) / 1, 2)
                edges = image.convert("L").filter(ImageFilter.FIND_EDGES)
                sharpness = round(ImageStat.Stat(edges).stddev[0], 2)
                ratio = width / height if height else 0
                if abs(ratio - expected_aspect_ratio) > aspect_tolerance:
                    issues.append("unexpected_aspect_ratio")
                if width < minimum_width or height < minimum_height:
                    issues.append("below_minimum_resolution")
                if brightness < minimum_brightness:
                    issues.append("underexposed")
                elif brightness > maximum_brightness:
                    issues.append("overexposed")
                if sharpness < minimum_sharpness:
                    issues.append("possible_blur_or_low_detail")
                digest = _difference_hash(image)
                for previous_path, previous_hash in hashes:
                    if _hash_distance(digest, previous_hash) <= duplicate_distance:
                        duplicate_of = previous_path
                        issues.append("near_duplicate_frame")
                        break
                hashes.append((str(path), digest))
        except (OSError, ValueError) as exc:
            issues.append("unreadable_or_corrupt_image")
        findings.append(VisualAssetFinding(
            path=str(path),
            status="flagged" if issues else "passed",
            width=width,
            height=height,
            brightness=brightness,
            sharpness=sharpness,
            duplicate_of=duplicate_of,
            issues=tuple(issues),
        ))

    flagged = sum(item.status == "flagged" for item in findings)
    if not findings:
        status = "no_images_to_check"
    elif flagged:
        status = "review_required"
    else:
        status = "technical_checks_passed"
    return VisualQualityReport(
        status=status,
        checked_count=len(findings),
        passed_count=len(findings) - flagged,
        flagged_count=flagged,
        findings=tuple(findings),
    )


def inspect_directory(
    directory: str | Path,
    **options: Any,
) -> VisualQualityReport:
    """Inspect rendered images below a directory, excluding reference inputs."""
    root = Path(directory)
    if not root.exists():
        return inspect_visual_assets([], **options)
    candidates = [
        path for path in sorted(root.rglob("*"))
        if path.is_file()
        and path.suffix.lower() in IMAGE_SUFFIXES
        and not any(part in REFERENCE_DIR_NAMES for part in path.parts)
    ]
    return inspect_visual_assets(candidates, **options)
