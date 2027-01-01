"""End-to-end orchestration of the Director's planning stages."""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from pathlib import Path
import json
import re
from typing import Any

from modules.director.asset_manager import AssetProductionManager
from modules.director.character_profiles import (
    CharacterProfile, load_character_profile, resolve_character_reference_path,
    save_generated_character_profile,
)
from modules.director.core import DirectorCore
from modules.director.creative_studio import build_creative_studio_brief
from modules.director.direction_engine import SceneDirectionEngine
from modules.director.models import EpisodePitch
from modules.director.narrative_review import NarrativeReviewEngine, NarrativeReviewReport
from modules.director.production_blueprint import ProductionBlueprint
from modules.director.production_blueprint_engine import ProductionBlueprintEngine
from modules.director.scene_direction import DirectionPlan
from modules.director.screenplay import Screenplay
from modules.director.screenplay_engine import ScreenplayEngine
from modules.director.visual_asset_engine import VisualAssetEngine
from modules.video_engine.providers import AnimationJob, AnimationProviderRegistry, AnimationRequest


@dataclass(frozen=True)
class StageResult:
    name: str
    status: str
    detail: str = ""


@dataclass(frozen=True)
class ProductionRun:
    episode: EpisodePitch | None
    screenplay: Screenplay | None
    review: NarrativeReviewReport | None
    direction: DirectionPlan | None
    blueprint: ProductionBlueprint | None
    asset_audit: dict[str, Any] | None
    stages: list[StageResult]
    status: str
    error: str | None = None
    visual_report: dict[str, Any] | None = None
    creative_brief: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "episode": self.episode.to_dict() if self.episode else None,
            "screenplay": self.screenplay.to_dict() if self.screenplay else None,
            "review": asdict(self.review) if self.review else None,
            "direction": self.direction.to_dict() if self.direction else None,
            "blueprint": self.blueprint.to_dict() if self.blueprint else None,
            "asset_audit": self.asset_audit,
            "stages": [asdict(stage) for stage in self.stages],
            "status": self.status,
            "error": self.error,
            "visual_report": asdict(self.visual_report) if self.visual_report else None,
            "creative_brief": self.creative_brief,
        }


class AutonomousProductionOrchestrator:
    """Coordinate planning stages with explicit stop conditions and audit output."""

    def __init__(
        self,
        director: DirectorCore,
        screenplay_engine: ScreenplayEngine,
        *,
        review_engine: NarrativeReviewEngine | None = None,
        direction_engine: SceneDirectionEngine | None = None,
        blueprint_engine: ProductionBlueprintEngine | None = None,
        asset_manager: AssetProductionManager | None = None,
        asset_base: str = ".",
        visual_engine: VisualAssetEngine | None = None,
        visual_output_directory: str = "output/assets/visuals",
        lead_character_profile: CharacterProfile | None = None,
        animation_registry: AnimationProviderRegistry | None = None,
        animation_output_directory: str = "output/kling",
        animation_duration_seconds: int = 5,
        character_profile_directory: str = "config/characters/generated",
    ) -> None:
        self.director = director
        self.screenplay_engine = screenplay_engine
        self.review_engine = review_engine or NarrativeReviewEngine()
        self.direction_engine = direction_engine or SceneDirectionEngine()
        self.blueprint_engine = blueprint_engine or ProductionBlueprintEngine()
        self.asset_manager = asset_manager
        self.asset_base = asset_base
        self.visual_engine = visual_engine
        self.visual_output_directory = visual_output_directory
        self.lead_character_profile = lead_character_profile
        self.animation_registry = animation_registry or AnimationProviderRegistry.with_free_first_defaults()
        self.animation_output_directory = animation_output_directory
        if animation_duration_seconds not in {5, 10}:
            raise ValueError("Animation duration must be 5 or 10 seconds.")
        self.animation_duration_seconds = animation_duration_seconds
        self.character_profile_directory = Path(character_profile_directory)

    def _bind_persisted_character_profiles(self, episode: EpisodePitch) -> EpisodePitch:
        """Reuse generated character bibles by stable ID or exact canonical name."""
        roots = (self.character_profile_directory, self.character_profile_directory.parent)
        by_id: dict[str, CharacterProfile] = {}
        by_name: dict[str, CharacterProfile] = {}
        for root in roots:
            if not root.is_dir():
                continue
            for path in root.glob("*.json"):
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    profile = CharacterProfile.from_dict(data)
                except (OSError, ValueError, TypeError, json.JSONDecodeError):
                    continue
                by_id[profile.character_id] = profile
                by_name[profile.canonical_name.casefold()] = profile
        characters = []
        changed = False
        for character in episode.characters:
            profile = by_id.get(character.character_id) or by_name.get(character.name.casefold())
            if profile is None:
                characters.append(character)
                continue
            bound_character = profile.to_blueprint()
            characters.append(bound_character)
            changed = changed or bound_character != character
        return replace(episode, characters=characters) if changed else episode

    def run(self, *, world_id: str | None = None) -> ProductionRun:
        stages: list[StageResult] = []
        episode = screenplay = review = direction = blueprint = audit = visual_report = creative_brief = None

        def failed(stage: str, exc: Exception) -> ProductionRun:
            stages.append(StageResult(stage, "failed", str(exc)))
            return ProductionRun(
                episode, screenplay, review, direction, blueprint, audit,
                stages, "failed", f"{stage}: {exc}", visual_report,
            )

        try:
            episode = self.director.create_next_pitch()
            if self.lead_character_profile is not None:
                episode = self.lead_character_profile.apply_to_episode(episode)
                stages.append(StageResult(
                    "character_binding", "completed",
                    f"{self.lead_character_profile.canonical_name} "
                    f"({self.lead_character_profile.character_id}) bound as lead",
                ))
            episode = self._bind_persisted_character_profiles(episode)
            stages.append(StageResult("character_universe_binding", "completed", "Persisted character identities reused by ID or exact canonical name."))
            stages.append(StageResult("concept", "completed", episode.title))
        except Exception as exc:
            return failed("concept", exc)

        try:
            screenplay = self.screenplay_engine.create(episode, world_id=world_id)
            creative_brief = build_creative_studio_brief(screenplay, self.lead_character_profile)
            stages.append(StageResult("screenplay", "completed", screenplay.screenplay_id))
            stages.append(StageResult("creative_studio", "completed", "Scene cards, dialogue review and continuity brief prepared."))
        except Exception as exc:
            return failed("screenplay", exc)

        try:
            review = self.review_engine.review(episode, screenplay)
            stages.append(StageResult(
                "narrative_review", "completed" if review.passed else "blocked",
                f"score={review.score}; warnings={len(review.warnings)}; blockers={len(review.blockers)}",
            ))
            if not review.passed:
                return ProductionRun(
                    episode, screenplay, review, None, None, None,
                    stages, "blocked_by_narrative_review",
                    "Narrative review reported blocker findings.",
                    creative_brief=creative_brief,
                )
        except Exception as exc:
            return failed("narrative_review", exc)

        try:
            direction = self.direction_engine.create(episode, screenplay)
            stages.append(StageResult("direction", "completed", direction.plan_id))
        except Exception as exc:
            return failed("direction", exc)

        try:
            blueprint = self.blueprint_engine.create(episode, screenplay, direction)
            stages.append(StageResult("production_blueprint", "completed", blueprint.blueprint_id))
        except Exception as exc:
            return failed("production_blueprint", exc)

        if self.visual_engine is not None:
            try:
                visual_report = self.visual_engine.produce(
                    episode, blueprint, output_directory=self.visual_output_directory,
                    screenplay=screenplay, direction=direction,
                )
                visual_status = "completed" if visual_report.success else "partial"
                stages.append(StageResult(
                    "visual_asset_production", visual_status,
                    f"{len(visual_report.generated)} generated; {len(visual_report.failed)} failed",
                ))
            except Exception as exc:
                return failed("visual_asset_production", exc)

        if self.asset_manager is None:
            stages.append(StageResult(
                "asset_audit", "not_configured",
                "No asset manager supplied; production readiness cannot be established.",
            ))
            return ProductionRun(
                episode, screenplay, review, direction, blueprint, None,
                stages, "awaiting_asset_audit", visual_report=visual_report,
                creative_brief=creative_brief,
            )

        try:
            audit = self.asset_manager.audit(blueprint, base=self.asset_base)
            stages.append(StageResult(
                "asset_audit", "ready" if audit["ready"] else "waiting",
                f"{audit['ready_count']}/{audit['required_count']} required assets ready",
            ))
        except Exception as exc:
            return failed("asset_audit", exc)

        return ProductionRun(
            episode, screenplay, review, direction, blueprint, audit,
            stages, "ready_for_production" if audit["ready"] else "awaiting_assets",
            visual_report=visual_report,
            creative_brief=creative_brief,
        )

    def prepare_animation(
        self,
        run: ProductionRun,
        *,
        provider_id: str = "kling_manual",
    ) -> AnimationJob:
        """Prepare a production job after machine-enforced quality gates.

        No human approval is requested at creative or production stages. The
        final rendered video is the sole user review checkpoint. The default
        Kling adapter remains a manual-import adapter and never spends credits.
        """
        if run.status in {"failed", "blocked_by_narrative_review"}:
            raise RuntimeError("Animation prompt export requires a successful creative and narrative run.")
        if run.blueprint is None:
            raise RuntimeError("Animation export requires a production blueprint.")
        if run.review is not None and not run.review.passed:
            raise RuntimeError("Animation prompt export is blocked by narrative quality findings.")
        if self.lead_character_profile is None:
            raise RuntimeError(
                "Animation export requires a configured canonical lead character profile."
            )

        if run.episode is None:
            raise RuntimeError("Animation export requires the generated episode cast.")
        profile = self.lead_character_profile
        profile_directory = self.character_profile_directory
        character_profiles: dict[str, CharacterProfile] = {profile.character_id: profile}
        for character in run.episode.characters:
            if character.character_id in character_profiles:
                continue
            try:
                character_profile = load_character_profile(character.character_id)
            except FileNotFoundError:
                try:
                    character_profile = load_character_profile(
                        character.character_id, profile_directory
                    )
                except FileNotFoundError:
                    character_profile = save_generated_character_profile(
                        character, profile_directory
                    )
            character_profiles[character.character_id] = character_profile

        character_by_name = {
            character.name.casefold(): character
            for character in run.episode.characters
        }
        screenplay_scenes = {
            scene.number: scene for scene in (run.screenplay.scenes if run.screenplay else [])
        }
        directed_scenes = {
            scene.scene_number: scene for scene in (run.direction.scenes if run.direction else [])
        }
        scenes: list[dict[str, Any]] = []
        for scene in run.blueprint.scenes:
            dialogue = " ".join(
                f"{cue.character} says in Tamil: {cue.text}" for cue in scene.dialogue
            )
            sounds = "; ".join(scene.sound_cues)
            screenplay_scene = screenplay_scenes.get(scene.scene_number)
            directed_scene = directed_scenes.get(scene.scene_number)
            scene_text = " ".join((
                screenplay_scene.visual_action if screenplay_scene else "",
                screenplay_scene.emotional_beat if screenplay_scene else "",
            )).casefold()
            scene_character_names = list(dict.fromkeys(
                cue.character for cue in scene.dialogue
            ))
            for character in run.episode.characters:
                if character.name.casefold() in scene_text and character.name not in scene_character_names:
                    scene_character_names.append(character.name)
            scene_character_ids = [
                character_by_name[name.casefold()].character_id
                for name in scene_character_names
                if name.casefold() in character_by_name
            ]
            if not scene_character_ids:
                scene_character_ids = [profile.character_id]

            directed_shots = {
                shot.number: shot for shot in (directed_scene.shots if directed_scene else [])
            }
            for shot in scene.shots:
                directed_shot = directed_shots.get(shot.shot_number)
                subject = directed_shot.subject if directed_shot else ""
                purpose = directed_shot.purpose if directed_shot else ""
                description_parts = [
                    f"Scene {scene.scene_number}, shot {shot.shot_number}.",
                    f"Shot type: {shot.shot_type}.",
                    f"Framing: {shot.framing}.",
                    f"Subject and action: {subject}.",
                    f"Shot purpose: {purpose}.",
                    f"Visual assets: {', '.join(shot.visual_asset_keys)}.",
                    "On-screen characters: " + ", ".join(scene_character_names) + ".",
                ]
                if dialogue:
                    description_parts.append(f"Dialogue context: {dialogue}.")
                if sounds:
                    description_parts.append(f"Sound context for later post-production: {sounds}.")
                if scene.transition_out:
                    description_parts.append(f"Transition: {scene.transition_out}.")
                shot_description = " ".join(description_parts)
                # The canonical identity lock is added at the last responsible
                # moment so every exported shot carries the same character anchors.
                from modules.director.character_consistency import CharacterConsistencyEngine
                consistency_engine = CharacterConsistencyEngine()
                identity_prompts = [
                    consistency_engine.build_shot_prompt(
                        character_profiles[character_id],
                        shot_description,
                        episode_id=run.blueprint.episode_id,
                    )
                    for character_id in scene_character_ids
                    if character_id in character_profiles
                ]
                final_shot_prompt = " ".join(identity_prompts) if identity_prompts else shot_description
                scenes.append({
                    "shot_id": f"scene-{scene.scene_number:03d}-shot-{shot.shot_number:03d}",
                    "description": final_shot_prompt,
                    "motion_direction": (
                        f"{shot.camera_movement}. Preserve the planned {shot.framing} framing; "
                        "natural, restrained cinematic movement."
                    ),
                    "character_id": scene_character_ids[0],
                    "character_ids": scene_character_ids,
                })

        episode_id = run.blueprint.episode_id
        safe_episode_id = re.sub(r"[^A-Za-z0-9_-]+", "-", episode_id).strip("-_")
        if not safe_episode_id:
            raise ValueError("Episode ID cannot be converted into a safe artifact filename.")
        reference_image = resolve_character_reference_path(profile)
        request = AnimationRequest(
            episode_id=episode_id,
            profile=profile,
            scenes=tuple(scenes),
            output_path=Path(self.animation_output_directory) / f"{safe_episode_id}.json",
            reference_image=str(reference_image) if reference_image else None,
            duration_seconds=self.animation_duration_seconds,
            character_profiles=character_profiles,
        )
        return self.animation_registry.get(provider_id).submit(request)

