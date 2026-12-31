"""Create lightweight animated SVG character assets locally."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from modules.director.asset_manager import AssetProductionManager
from modules.visual_engine.svg_provider import ProceduralSVGProvider


@dataclass(frozen=True)
class AnimationFrameSequence:
    asset_key: str
    frame_paths: list[str]
    fps: int
    duration_seconds: float


@dataclass(frozen=True)
class AnimationAsset:
    asset_key: str
    path: str
    expression: str
    motion: str
    registered: bool


class CharacterAnimationEngine:
    """Create self-animating SVG character assets with no model downloads.

    SVG SMIL motion can be previewed in compatible browsers. It is not a video
    format and must be rendered to frames before MP4 assembly.
    """

    def __init__(
        self,
        provider: ProceduralSVGProvider | None = None,
        asset_manager: AssetProductionManager | None = None,
    ) -> None:
        self.provider = provider or ProceduralSVGProvider()
        self.asset_manager = asset_manager

    @staticmethod
    def _filename(asset_key: str) -> str:
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", asset_key).strip("-")
        if not slug:
            raise ValueError("Asset key cannot be converted to a safe filename.")
        return slug + ".animated.svg"

    def create_frames(
        self,
        *,
        asset_key: str,
        character_name: str,
        visual_identity: str,
        output_directory: str | Path = "output/assets/animation_frames",
        frame_count: int = 24,
        fps: int = 12,
        expression: str = "curious",
        motion: str = "idle",
        transparent_background: bool = False,
    ) -> AnimationFrameSequence:
        """Export a numbered sequence of static SVG frames for later rasterisation."""
        if not asset_key.strip():
            raise ValueError("Animation asset key is required.")
        if frame_count < 2 or frame_count > 300:
            raise ValueError("Frame count must be between 2 and 300.")
        if fps < 1 or fps > 60:
            raise ValueError("FPS must be between 1 and 60.")
        root = Path(output_directory).expanduser().resolve()
        root.mkdir(parents=True, exist_ok=True)
        slug = self._filename(asset_key).replace(".animated.svg", "")
        paths: list[str] = []
        for index in range(frame_count):
            svg = self.provider.create_character_frame(
                character_name,
                visual_identity,
                frame_index=index,
                frame_count=frame_count,
                expression=expression,
                motion=motion,
                transparent_background=transparent_background,
            )
            target = root / f"{slug}_{index + 1:04d}.svg"
            target.write_text(svg, encoding="utf-8")
            paths.append(str(target))
        return AnimationFrameSequence(
            asset_key=asset_key,
            frame_paths=paths,
            fps=fps,
            duration_seconds=frame_count / fps,
        )

    def create(
        self,
        *,
        asset_key: str,
        character_name: str,
        visual_identity: str,
        output_directory: str | Path = "output/assets/animation",
        expression: str = "curious",
        motion: str = "idle",
    ) -> AnimationAsset:
        if not asset_key.strip():
            raise ValueError("Animation asset key is required.")
        svg = self.provider.create_animated_character(
            character_name, visual_identity, expression=expression, motion=motion
        )
        root = Path(output_directory).expanduser().resolve()
        root.mkdir(parents=True, exist_ok=True)
        target = root / self._filename(asset_key)
        target.write_text(svg, encoding="utf-8")
        registered = self.asset_manager is not None
        if self.asset_manager is not None:
            self.asset_manager.register(
                asset_key,
                "character_animation",
                target,
                {
                    "path": str(target),
                    "rights_basis": "original",
                    "creator": "AI Director procedural SVG animation provider",
                    "media_type": "image/svg+xml",
                    "creation_method": (
                        "Generated locally from an original character description "
                        "using original SVG vector shapes and SVG SMIL keyframe animation."
                    ),
                },
                notes=(
                    "Browser-previewable procedural animation; not an MP4. "
                    "Review appearance and motion before publication."
                ),
            )
        return AnimationAsset(
            asset_key=asset_key,
            path=str(target),
            expression=expression,
            motion=motion,
            registered=registered,
        )
