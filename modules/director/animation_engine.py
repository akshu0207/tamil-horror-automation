"""Create lightweight animated SVG character assets locally."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from modules.director.asset_manager import AssetProductionManager
from modules.visual_engine.svg_provider import ProceduralSVGProvider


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
