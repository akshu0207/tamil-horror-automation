"""Generate lightweight local visual assets for a production blueprint."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from modules.director.asset_manager import AssetProductionManager
from modules.director.character_profiles import (
    load_character_profile, resolve_character_reference_path,
    save_generated_character_profile,
)
from modules.director.models import EpisodePitch
from modules.director.production_blueprint import ProductionBlueprint
from modules.director.scene_direction import DirectionPlan
from modules.director.screenplay import Screenplay
from modules.director.visual_quality_control import inspect_directory
from modules.visual_engine.svg_provider import ProceduralSVGProvider


@dataclass(frozen=True)
class VisualProductionReport:
    generated: list[str]
    skipped: list[str]
    failed: dict[str, str]
    output_directory: str
    quality_control: dict[str, object]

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
        screenplay: Screenplay | None = None,
        direction: DirectionPlan | None = None,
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
        character_reference_jobs: dict[str, dict[str, object]] = {}
        benchmark_reports: dict[str, dict[str, object]] = {}
        screenplay_scenes = {scene.number: scene for scene in screenplay.scenes} if screenplay else {}
        directed_scenes = {scene.scene_number: scene for scene in direction.scenes} if direction else {}

        for requirement in blueprint.asset_requirements:
            if requirement.asset_type not in {"environment_visual", "character_visual"}:
                continue
            target = root / self._filename(requirement.asset_key)
            try:
                if requirement.asset_type == "environment_visual":
                    svg = self.provider.create_environment(episode.title, requirement.description)
                    scene_match = re.search(r"scene-(\d+)-environment", requirement.asset_key)
                    scene_number = int(scene_match.group(1)) if scene_match else None
                    scripted = screenplay_scenes.get(scene_number)
                    directed = directed_scenes.get(scene_number)
                    scene_context = {
                        "scene_number": scene_number,
                        "screenplay_heading": scripted.heading if scripted else requirement.description,
                        "visual_action": scripted.visual_action if scripted else "",
                        "emotional_beat": scripted.emotional_beat if scripted else "",
                        "screenplay_camera_direction": scripted.camera_direction if scripted else "",
                        "director_location": directed.location if directed else "",
                        "lighting": directed.lighting if directed else "",
                        "atmosphere": directed.atmosphere if directed else "",
                        "shots": [
                            {
                                "shot_type": shot.shot_type, "framing": shot.framing,
                                "camera_movement": shot.camera_movement, "subject": shot.subject,
                                "purpose": shot.purpose, "duration_seconds": shot.duration_seconds,
                            }
                            for shot in (directed.shots if directed else [])
                        ],
                    }
                    prompt_parts = [
                        "Create an original cinematic 3D anime horror environment in vertical 9:16.",
                        "Build a coherent, physically plausible location with layered foreground, midground and background, tactile materials, motivated practical lighting, atmospheric depth and a clear visual focal point.",
                        f"Episode: {episode.title}.",
                        f"Scene heading: {scene_context['screenplay_heading']}.",
                    ]
                    for label, value in (
                        ("Location", scene_context["director_location"]),
                        ("Action", scene_context["visual_action"]),
                        ("Emotional beat", scene_context["emotional_beat"]),
                        ("Lighting", scene_context["lighting"]),
                        ("Atmosphere", scene_context["atmosphere"]),
                        ("Camera direction", scene_context["screenplay_camera_direction"]),
                    ):
                        if value:
                            prompt_parts.append(f"{label}: {value}.")
                    if scene_context["shots"]:
                        prompt_parts.append("Shot composition guidance: " + "; ".join(
                            f"{shot['shot_type']} shot, {shot['framing']} framing, "
                            f"{shot['camera_movement']}; subject {shot['subject']}; purpose {shot['purpose']}"
                            for shot in scene_context["shots"]
                        ) + ".")
                    prompt_parts.append(
                        "Maintain spatial continuity with other scenes at the same location. "
                        "No characters unless explicitly requested; no lettering or subtitles."
                    )
                    prompt_briefs.append({
                        "asset_key": requirement.asset_key,
                        "asset_type": requirement.asset_type,
                        "status": "prompt_ready",
                        "style": "cinematic 3D anime horror; detailed grounded Tamil environment",
                        "aspect_ratio": "9:16",
                        "scene_context": scene_context,
                        "prompt": " ".join(prompt_parts),
                        "negative_prompt": "flat vector art, geometric placeholder shapes, random cultural props without screenplay justification, inconsistent architecture, text, subtitles, watermark, copied film locations or franchise imagery",
                        "reference_images": [],
                        "human_review_required": False,
                    })
                else:
                    character = characters.get(requirement.character_id or "")
                    if character is None:
                        raise ValueError("Blueprint references an unknown character identity.")
                    # Create the local placeholder for this declared character asset.
                    svg = self.provider.create_character(character.name, character.visual_identity)
                    profile = None
                    profile_directory = root / "character-profiles"
                    try:
                        profile = load_character_profile(requirement.character_id or "")
                    except FileNotFoundError:
                        try:
                            profile = load_character_profile(
                                requirement.character_id or "", profile_directory
                            )
                        except FileNotFoundError:
                            # The Director owns character-bible creation; no manual character approval.
                            profile = save_generated_character_profile(
                                character, profile_directory
                            )
                    reference_path = (
                        resolve_character_reference_path(profile)
                        if profile is not None else None
                    )
                    reference_exists = bool(
                        reference_path and (Path(__file__).resolve().parents[2] / reference_path).is_file()
                    )
                    from modules.director.character_consistency import CharacterConsistencyEngine
                    consistency_spec = CharacterConsistencyEngine().build_reference_spec(profile)
                    reference_output = (
                        Path("output/assets/character-references")
                        / (requirement.character_id or "unknown")
                        / "master-reference.png"
                    ).as_posix()
                    reference_prompt = consistency_spec.generation_prompt
                    benchmark = profile.visual_reference.get("video_benchmark", {}) if profile else {}
                    benchmark_report = None
                    benchmark_frame_paths: list[str] = []
                    if requirement.character_id == "aathirai" and isinstance(benchmark, dict):
                        benchmark_path = str(benchmark.get("asset_path", "")).strip()
                        if benchmark_path:
                            # Do not extract or attach benchmark frames: the clip contains
                            # unwanted wording/overlays, and image models can copy them.
                            # The benchmark remains descriptive style context only.
                            benchmark_report = {
                                "status": "style_only_not_attached",
                                "video_path": benchmark_path,
                                "frame_paths": [],
                                "detail": (
                                    "Benchmark video is not supplied to image generation. "
                                    "Use visual mood only; ignore all wording and overlays."
                                ),
                            }
                            benchmark_reports["aathirai"] = benchmark_report
                            reference_prompt += (
                                " Use the creator-selected benchmark for visual mood, "
                                "lighting, framing and natural performance only. Do not "
                                "reproduce any wording, captions, titles, logos, watermarks "
                                "or graphic overlays from it. The approved master image and "
                                "written character bible are the only identity references. "
                                "Generate clean footage/artwork with no on-screen text."
                            )
                    # Only the approved master image may be sent as a character reference.
                    combined_reference_images = [reference_path] if reference_exists else []
                    reference_job = {
                        "character_id": requirement.character_id,
                        "canonical_name": consistency_spec.canonical_name,
                        "status": "already_available" if reference_exists else "queued_pending_image_provider",
                        "output_path": reference_output,
                        "prompt": reference_prompt,
                        "negative_prompt": consistency_spec.negative_prompt,
                        "style": "cinematic 3D anime horror; natural young-adult proportions",
                        "aspect_ratio": "9:16",
                        "identity_anchors": list(consistency_spec.immutable_anchors),
                        "visual_benchmark": benchmark_report.to_dict() if benchmark_report else None,
                        "reference_frames": [],
                        "benchmark_reference_policy": "style_only_not_sent_to_image_provider",
                        "reuse_policy": "Generate once per character identity; reuse the same master reference for all shots and episodes.",
                        "human_review_required": False,
                    }
                    character_reference_jobs[requirement.character_id or "unknown"] = reference_job
                    prompt_briefs.append({
                        "asset_key": requirement.asset_key,
                        "asset_type": requirement.asset_type,
                        "status": "prompt_ready",
                        "character_id": requirement.character_id,
                        "canonical_name": profile.canonical_name if profile else character.name,
                        "style": "cinematic 3D anime horror; natural young-adult proportions",
                        "aspect_ratio": "9:16",
                        "prompt": reference_prompt,
                        "negative_prompt": consistency_spec.negative_prompt,
                        "reference_images": combined_reference_images,
                        "reference_generation_required": not reference_exists,
                        "reference_generation_job": reference_job,
                        "human_review_required": False,
                        "reference_note": (
                            "Use this exact canonical reference image as the identity anchor."
                            if reference_exists else
                            "A reusable reference-generation job has been queued for the configured image provider; no human character approval is required."
                        ),
                    })
                    if not reference_exists:
                        skipped.append(requirement.asset_key)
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

        quality_report = inspect_directory(root).to_dict()
        brief_path = root / "visual-production-brief.json"
        brief_path.write_text(
            json.dumps({
                "episode_id": episode.episode_id,
                "visual_style": "cinematic_3d_anime_horror",
                "default_aspect_ratio": "9:16",
                "provider_calls_made": False,
                "human_review_required": False,
                "assets": prompt_briefs,
                "character_reference_jobs": character_reference_jobs,
                "character_visual_benchmarks": benchmark_reports,
                "visual_quality_control": quality_report,
                "limitations": [
                    "SVG files in this directory are placeholders, not final cinematic artwork.",
                    "Character reference jobs are queued as provider-neutral instructions; an image-generation provider must be connected to create the PNG files.",
                    "The Aathirai benchmark video is style-only metadata and is never extracted or attached to image-generation requests, preventing embedded wording or overlays from leaking into new artwork.",
                    "New character reference sheets are marked for automatic generation and do not create an intermediate human approval gate.",
                ],
            }, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return VisualProductionReport(
            generated=generated,
            skipped=skipped,
            failed=failed,
            output_directory=str(root),
            quality_control=quality_report,
        )
