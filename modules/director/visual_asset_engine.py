"""Generate lightweight local visual assets for a production blueprint."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from modules.director.asset_manager import AssetProductionManager
from modules.director.character_profiles import load_character_profile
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
    """Create local SVG placeholders plus reference-aware briefs for final artwork.

    The prompt brief is provider-neutral. No external image API is called and
    procedural SVG output is never treated as approved production artwork.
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
        prompt_briefs: list[dict[str, object]] = []

        for requirement in blueprint.asset_requirements:
            if requirement.asset_type not in {"environment_visual", "character_visual"}:
                continue
            target = root / self._filename(requirement.asset_key)
            try:
                if requirement.asset_type == "environment_visual":
                    svg = self.provider.create_environment(episode.title, requirement.description)
                    prompt_briefs.append({
                        "asset_key": requirement.asset_key,
                        "asset_type": requirement.asset_type,
                        "status": "prompt_ready",
                        "style": "cinematic 3D anime horror; detailed grounded Tamil environment",
                        "aspect_ratio": "9:16",
                        "prompt": (
                            "Create an original cinematic 3D anime horror environment in vertical 9:16. "
                            "Use believable Tamil regional architecture, culturally grounded materials, "
                            "layered cinematic composition, atmospheric practical lighting, natural "
                            "textures and suspenseful but readable staging. Scene direction: "
                            + requirement.description
                        ),
                        "negative_prompt": "flat vector art, geometric placeholder shapes, text, watermark, copied film locations or franchise imagery",
                        "reference_images": [],
                        "human_review_required": True,
                    })
                else:
                    character = characters.get(requirement.character_id or "")
                    if character is None:
                        raise ValueError("Blueprint references an unknown character identity.")
                    profile = None
                    try:
                        profile = load_character_profile(requirement.character_id or "")
                    except FileNotFoundError:
                        profile = None
                    reference_path = (
                        profile.visual_reference.get("asset_path")
                        if profile is not None else None
                    )
                    reference_exists = bool(
                        reference_path and (Path.cwd() / reference_path).is_file()
                    )
                    prompt_briefs.append({
                        "asset_key": requirement.asset_key,
                        "asset_type": requirement.asset_type,
                        "status": "prompt_ready" if reference_exists else "blocked_missing_reference",
                        "character_id": requirement.character_id,
                        "canonical_name": profile.canonical_name if profile else character.name,
                        "style": "cinematic 3D anime horror; natural young-adult proportions",
                        "aspect_ratio": "9:16",
                        "prompt": (
                            "Create an original cinematic 3D anime character image. Preserve the "
                            "same identity, facial anatomy, warm-brown skin tone, realistic-scale "
                            "dark-brown eyes, long black braid, indigo cotton kurta, silver earrings "
                            "and copper pendant shown in the supplied canonical reference. Natural "
                            "human proportions, believable facial acting, subtle skin texture, "
                            "restrained stylisation. Character details: " + character.visual_identity
                        ),
                        "negative_prompt": (
                            profile.visual_reference.get("negative_prompt", "")
                            if profile else "childlike proportions, inconsistent face, wardrobe changes, text, watermark"
                        ),
                        "reference_images": [reference_path] if reference_exists else [],
                        "human_review_required": True,
                        "reference_note": (
                            "Use this exact approved reference image as the identity anchor."
                            if reference_exists else "Canonical reference image is missing; do not generate final character art."
                        ),
                    })
                    if not reference_exists:
                        skipped.append(requirement.asset_key)
                        continue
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
                                "Generated locally as a procedural SVG placeholder; not final artwork."
                            ),
                        },
                        notes="Placeholder only. Replace with reference-aware cinematic artwork and obtain human approval.",
                        status="placeholder",
                    )
                generated.append(requirement.asset_key)
            except (OSError, TypeError, ValueError, KeyError) as exc:
                failed[requirement.asset_key] = str(exc)

        brief_path = root / "visual-production-brief.json"
        brief_path.write_text(
            json.dumps({
                "episode_id": episode.episode_id,
                "visual_style": "cinematic_3d_anime_horror",
                "default_aspect_ratio": "9:16",
                "provider_calls_made": False,
                "human_review_required": True,
                "assets": prompt_briefs,
                "limitations": [
                    "SVG files in this directory are placeholders, not final cinematic artwork.",
                    "Prompt briefs do not create images; connect an approved image provider or create artwork manually.",
                    "Character reference paths must exist and be supplied to the image provider for identity consistency.",
                ],
            }, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return VisualProductionReport(
            generated=generated,
            skipped=skipped,
            failed=failed,
            output_directory=str(root),
        )
