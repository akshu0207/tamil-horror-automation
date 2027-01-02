"""Run the autonomous Director pipeline and persist its artefacts locally."""
from __future__ import annotations

import argparse
import json
import os

from dotenv import load_dotenv

from modules.director.core import DirectorCore, OfflineConceptProvider
from modules.director.asset_manager import AssetProductionManager
from modules.director.visual_asset_engine import VisualAssetEngine
from modules.director.memory import DirectorMemory
from modules.director.ollama_provider import OllamaCreativeProvider
from modules.director.api_provider import OpenAICompatibleProvider
from modules.director.openai_responses_provider import OpenAIResponsesCreativeProvider
from modules.director.image_provider import ImageProviderRegistry
from modules.director.image_generation_pipeline import VisualImageGenerationPipeline
from modules.director.openai_image_provider import OpenAIImageProvider
from modules.director.orchestrator import AutonomousProductionOrchestrator
from modules.director.character_profiles import load_character_profile
from modules.director.screenplay_engine import OfflineScreenplayProvider, ScreenplayEngine
from modules.production_manager.recorder import ProductionRunRecorder
from modules.production_manager.store import ProductionStore
from modules.video_engine.providers import (
    AnimationProviderRegistry, GoogleFlowCLIProvider,
)


def main() -> int:
    # Load local credentials/config without overriding explicitly supplied shell env.
    load_dotenv(override=False)
    parser = argparse.ArgumentParser(description="Autonomously create and record a Tamil-first AI Director planning run.")
    parser.add_argument("--provider", choices=("offline", "ollama", "api", "openai"), default="openai")
    parser.add_argument("--model", default="qwen2.5:3b")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--character", default="none", help="Optional recurring character profile; use aathirai for the Aathirai series.")
    parser.add_argument("--memory-database", default="data/director_memory.sqlite3")
    parser.add_argument("--database", default="data/production.db")
    parser.add_argument("--output-directory", default="output/production")
    parser.add_argument(
        "--animation-provider", choices=("google_flow_cli",),
        default="google_flow_cli",
        help="Google Flow CLI exports guarded per-shot commands; it never executes them.",
    )
    parser.add_argument("--animation-output-directory", default="output/flow")
    parser.add_argument("--flow-profile", default=os.getenv("TAMIL_HORROR_FLOW_PROFILE", "flow-test"))
    parser.add_argument("--flow-max-credits-per-clip", type=int, default=12)
    parser.add_argument(
        "--image-provider", choices=("none", "openai"), default="none",
        help="Optional still-image provider. OpenAI requires OPENAI_IMAGE_ALLOW_PAID_USAGE=true.",
    )
    parser.add_argument("--image-model", default=None)
    args = parser.parse_args()
    if args.flow_max_credits_per_clip < 1:
        parser.error("--flow-max-credits-per-clip must be at least 1.")

    memory = DirectorMemory(args.memory_database)
    if args.provider == "ollama":
        provider = OllamaCreativeProvider(model=args.model, base_url=args.ollama_url)
        screenplay_provider = provider
    elif args.provider == "openai":
        if os.getenv("OPENAI_ALLOW_PAID_USAGE", "").strip().lower() != "true":
            raise SystemExit(
                "OpenAI API calls may incur charges. Set OPENAI_ALLOW_PAID_USAGE=true "
                "only after you explicitly approve API spending."
            )
        provider = OpenAIResponsesCreativeProvider()
        screenplay_provider = provider
    elif args.provider == "api":
        provider = OpenAICompatibleProvider()
        screenplay_provider = provider
    else:
        provider = OfflineConceptProvider()
        screenplay_provider = OfflineScreenplayProvider()
    profile = None if args.character.strip().lower() in {"", "none"} else load_character_profile(args.character)
    director = DirectorCore(memory, provider)
    asset_manager = AssetProductionManager("data/director_assets.sqlite3")
    visual_engine = VisualAssetEngine(asset_manager=asset_manager)
    animation_registry = AnimationProviderRegistry()
    animation_registry.register(GoogleFlowCLIProvider(
        profile=args.flow_profile,
        max_credits_per_clip=args.flow_max_credits_per_clip,
    ))
    orchestrator = AutonomousProductionOrchestrator(
        director, ScreenplayEngine(screenplay_provider),
        lead_character_profile=profile, asset_manager=asset_manager,
        asset_base=".", visual_engine=visual_engine,
        visual_output_directory="output/assets/visuals",
        animation_registry=animation_registry,
        animation_output_directory=args.animation_output_directory,
    )
    run = orchestrator.run()
    print(f"Director status: {run.status}")
    print(f"Episode: {run.episode.title if run.episode else 'not created'}")
    print(f"Scenes: {len(run.direction.scenes) if run.direction else 0}")

    # A failed concept/screenplay stage has no episode to persist. Report the
    # actual orchestration error instead of masking it with a recorder exception.
    if run.episode is None or run.status == "failed":
        if run.error:
            print(f"ERROR: {run.error}")
        for stage in run.stages:
            print(f"{stage.name}: {stage.status} — {stage.detail}")
        return 1

    image_report = None
    if args.image_provider == "openai":
        image_registry = ImageProviderRegistry()
        image_registry.register(OpenAIImageProvider(model=args.image_model))
        visual_brief = "output/assets/visuals/visual-production-brief.json"
        image_report = VisualImageGenerationPipeline(
            image_registry, "openai-image", project_root=".",
        ).run(
            visual_brief,
            output_directory="output/assets/generated-images",
        )
        print(
            "Image generation: "
            f"{len(image_report.completed)} completed, "
            f"{len(image_report.failed)} failed, "
            f"{len(image_report.skipped)} skipped."
        )
        print(f"Image manifest: {image_report.manifest_path}")
    record = ProductionRunRecorder(
        ProductionStore(args.database), args.output_directory
    ).record(run)
    print(f"Shots recorded: {len(record['shot_records'])}")
    print(f"Production artifact: {record['artifact_path']}")
    animation_job = None
    if run.blueprint is not None and run.review is not None and run.review.passed:
        animation_job = orchestrator.prepare_animation(run, provider_id=args.animation_provider)
    if animation_job is not None:
        print(f"Animation package: {animation_job.artifact_path}")
        print(animation_job.message)
        if args.animation_provider == "google_flow_cli":
            print("Google Flow generation: commands prepared only; no Flow credits were spent.")
    if run.error:
        print(f"ERROR: {run.error}")
    for stage in run.stages:
        print(f"{stage.name}: {stage.status} — {stage.detail}")
    if image_report is not None and not image_report.success:
        return 1
    return 0 if run.status != "failed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
