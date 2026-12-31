"""Generate lightweight local visual assets for a production blueprint."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from modules.director.asset_manager import AssetProductionManager
from modules.director.models import EpisodePitch
from modules.director.production_blueprint import ProductionBlueprint
from modules.visual_engine.svg_provider import ProceduralSVGProvider


@dataclass(frozen=True)
class VisualProductionReport:
    generated: list[str]
    skipped: list[str]
    failed: dict[str, str]
    output_directory: str

    @property
    def success(self) -> bool:
        return not self.failed


class VisualAssetEngine:
    """Produce original SVG concept art without cloud calls or extra dependencies.

    Only environment and character visuals are generated. Voice and sound assets
    remain pending for their dedicated production engines.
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
        return slug + ".svg"

    def produce(
        self,
        episode: EpisodePitch,
        blueprint: ProductionBlueprint,
        *,
        output_directory: str | Path = "output/assets/visuals",
    ) -> VisualProductionReport:
        if blueprint.episode_id != episode.episode_id:
            raise ValueError("Blueprint belongs to a different episode.")
        root = Path(output_directory).expanduser().resolve()
        root.mkdir(parents=True, exist_ok=True)
        characters = {item.character_id: item for item in episode.characters}
        generated: list[str] = []
        skipped: list[str] = []
        failed: dict[str, str] = {}

        for requirement in blueprint.asset_requirements:
            if requirement.asset_type not in {"environment_visual", "character_visual"}:
                continue
            target = root / self._filename(requirement.asset_key)
            try:
                if requirement.asset_type == "environment_visual":
                    svg = self.provider.create_environment(episode.title, requirement.description)
                else:
                    character = characters.get(requirement.character_id or "")
                    if character is None:
                        raise ValueError("Blueprint references an unknown character identity.")
                    svg = self.provider.create_character(character.name, character.visual_identity)
                target.write_text(svg, encoding="utf-8")
                if self.asset_manager is not None:
                    self.asset_manager.register(
                        requirement.asset_key,
                        requirement.asset_type,
                        target,
                        {
                            "path": str(target),
                            "rights_basis": "original",
                            "creator": "AI Director procedural SVG provider",
                            "media_type": "image/svg+xml",
                            "creation_method": (
                                "Generated locally from original episode and character "
                                "descriptions using deterministic procedural SVG primitives."
                            ),
                        },
                        notes="Procedural concept art; review visual suitability before publication.",
                    )
                generated.append(requirement.asset_key)
            except (OSError, TypeError, ValueError, KeyError) as exc:
                failed[requirement.asset_key] = str(exc)

        return VisualProductionReport(
            generated=generated,
            skipped=skipped,
            failed=failed,
            output_directory=str(root),
        )
