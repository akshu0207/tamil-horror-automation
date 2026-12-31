"""End-to-end orchestration of the Director's planning stages."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from modules.director.asset_manager import AssetProductionManager
from modules.director.character_profiles import CharacterProfile
from modules.director.core import DirectorCore
from modules.director.direction_engine import SceneDirectionEngine
from modules.director.models import EpisodePitch
from modules.director.narrative_review import NarrativeReviewEngine, NarrativeReviewReport
from modules.director.production_blueprint import ProductionBlueprint
from modules.director.production_blueprint_engine import ProductionBlueprintEngine
from modules.director.scene_direction import DirectionPlan
from modules.director.screenplay import Screenplay
from modules.director.screenplay_engine import ScreenplayEngine
from modules.director.visual_asset_engine import VisualAssetEngine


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

    def run(self, *, world_id: str | None = None) -> ProductionRun:
        stages: list[StageResult] = []
        episode = screenplay = review = direction = blueprint = audit = visual_report = None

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
            stages.append(StageResult("concept", "completed", episode.title))
        except Exception as exc:
            return failed("concept", exc)

        try:
            screenplay = self.screenplay_engine.create(episode, world_id=world_id)
            stages.append(StageResult("screenplay", "completed", screenplay.screenplay_id))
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
                    episode, blueprint, output_directory=self.visual_output_directory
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
        )
