"""Resume animation export from a previously recorded Director production artifact.

This command does not call the Director API or regenerate the story.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from modules.director.asset_manager import AssetProductionManager
from modules.director.character_profiles import CharacterProfile
from modules.director.core import DirectorCore, OfflineConceptProvider
from modules.director.memory import DirectorMemory
from modules.director.models import EpisodePitch
from modules.director.narrative_review import NarrativeReviewReport, ReviewFinding
from modules.director.orchestrator import (
    AutonomousProductionOrchestrator, ProductionRun, StageResult,
)
from modules.director.production_blueprint import (
    AssetRequirement, DialogueCue, ProductionBlueprint, ProductionScene,
    ProductionShot,
)
from modules.director.scene_direction import (
    DirectionPlan, PerformanceCue, SceneDirection, ShotPlan,
)
from modules.director.screenplay import Screenplay
from modules.director.screenplay_engine import ScreenplayEngine, OfflineScreenplayProvider
from modules.video_engine.providers import AnimationProviderRegistry, GoogleFlowCLIProvider
from modules.video_engine.jobs import AnimationJobStore


def restore_run(path: Path) -> ProductionRun:
    payload = json.loads(path.read_text(encoding="utf-8"))
    data = payload["run"]
    episode = EpisodePitch.from_dict(data["episode"])
    screenplay = Screenplay.from_dict(data["screenplay"])
    review_data = data["review"]
    review = NarrativeReviewReport(
        screenplay_id=review_data["screenplay_id"],
        findings=[ReviewFinding(**item) for item in review_data.get("findings", [])],
        reviewer=review_data.get("reviewer", "offline-heuristic"),
        limitations=tuple(review_data.get("limitations", [])),
    )
    direction_data = data["direction"]
    direction = DirectionPlan(
        screenplay_id=direction_data["screenplay_id"],
        episode_id=direction_data["episode_id"],
        plan_id=direction_data.get("plan_id", ""),
        director=direction_data.get("director", "restored-artifact"),
        scenes=[
            SceneDirection(
                scene_number=scene["scene_number"],
                location=scene["location"], lighting=scene["lighting"],
                atmosphere=scene["atmosphere"], transition_out=scene["transition_out"],
                shots=[ShotPlan(**shot) for shot in scene["shots"]],
                performances=[PerformanceCue(**cue) for cue in scene.get("performances", [])],
                sound_design=scene.get("sound_design", []),
            )
            for scene in direction_data["scenes"]
        ],
    )
    blueprint_data = data["blueprint"]
    blueprint = ProductionBlueprint(
        episode_id=blueprint_data["episode_id"],
        screenplay_id=blueprint_data["screenplay_id"],
        direction_plan_id=blueprint_data["direction_plan_id"],
        blueprint_id=blueprint_data.get("blueprint_id", ""),
        status=blueprint_data.get("status", "planning"),
        scenes=[
            ProductionScene(
                scene_number=scene["scene_number"],
                shots=[ProductionShot(**shot) for shot in scene["shots"]],
                dialogue=[DialogueCue(**cue) for cue in scene.get("dialogue", [])],
                sound_cues=scene.get("sound_cues", []),
                transition_out=scene["transition_out"],
            )
            for scene in blueprint_data["scenes"]
        ],
        asset_requirements=[
            AssetRequirement(**item) for item in blueprint_data.get("asset_requirements", [])
        ],
    )
    stages = [StageResult(**item) for item in data.get("stages", [])]
    return ProductionRun(
        episode=episode, screenplay=screenplay, review=review,
        direction=direction, blueprint=blueprint,
        asset_audit=data.get("asset_audit"), stages=stages,
        status=data["status"], error=data.get("error"),
        visual_report=None, creative_brief=data.get("creative_brief"),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Google Flow clips from an existing Director production artifact.")
    parser.add_argument("artifact", help="Path to output/production/<episode>.json")
    parser.add_argument("--output-directory", default="output/flow")
    parser.add_argument("--flow-profile", default="default")
    parser.add_argument("--max-credits-per-clip", type=int, default=3)
    parser.add_argument("--max-total-credits", type=int, default=30)
    parser.add_argument("--database", default="data/animation_jobs.sqlite3")
    args = parser.parse_args()
    if args.max_credits_per_clip < 1 or args.max_total_credits < 1:
        parser.error("Flow credit limits must be positive.")

    artifact_path = Path(args.artifact)
    run = restore_run(artifact_path)
    if run.status in {"failed", "blocked_by_narrative_review"}:
        raise SystemExit(f"Cannot resume animation export from status: {run.status}")

    registry = AnimationProviderRegistry()
    registry.register(GoogleFlowCLIProvider(
        profile=args.flow_profile,
        max_credits_per_clip=args.max_credits_per_clip,
        max_total_credits=args.max_total_credits,
        job_store=AnimationJobStore(args.database),
    ))
    memory = DirectorMemory(":memory:")
    orchestrator = AutonomousProductionOrchestrator(
        DirectorCore(memory, OfflineConceptProvider()),
        ScreenplayEngine(OfflineScreenplayProvider()),
        animation_registry=registry,
        animation_output_directory=args.output_directory,
    )
    job = orchestrator.prepare_animation(run)
    print(f"Episode: {run.episode.title}")
    print(f"Animation package: {job.artifact_path}")
    print(f"Clip directory: {Path(args.output_directory) / 'clips' / run.blueprint.episode_id}")
    print(job.message)
    print(f"Google Flow job status: {job.status}")
    print(f"Generated clips: {len(job.metadata.get('completed_shots', []))}")
    print(f"Reserved episode credit budget: {job.metadata.get('reserved_credit_budget', 0)}/{args.max_total_credits}")
    print("OpenAI Director API: not called; the saved story artifact was reused.")
    if job.status != "completed":
        print("Flow generation did not finish. Inspect the job record before retrying; billed requests are never retried automatically.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
