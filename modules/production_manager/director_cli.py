"""Run the Director planning pipeline and persist its artefacts locally."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from modules.director.core import DirectorCore, OfflineConceptProvider
from modules.director.asset_manager import AssetProductionManager
from modules.director.visual_asset_engine import VisualAssetEngine
from modules.director.memory import DirectorMemory
from modules.director.ollama_provider import OllamaCreativeProvider
from modules.director.orchestrator import AutonomousProductionOrchestrator
from modules.director.character_profiles import load_character_profile
from modules.director.character_universe import CharacterUniverseManager
from modules.director.dialogue_approval import DialogueApprovalLedger
from modules.director.screenplay_engine import OfflineScreenplayProvider, ScreenplayEngine
from modules.production_manager.recorder import ProductionRunRecorder
from modules.production_manager.store import ProductionStore


def main() -> int:
    parser = argparse.ArgumentParser(description="Create and record an AI Director planning run.")
    parser.add_argument("--provider", choices=("offline", "ollama"), default="offline")
    parser.add_argument("--model", default="qwen2.5:3b")
    parser.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    parser.add_argument("--character", default="aathirai")
    parser.add_argument("--memory-database", default="data/director_memory.sqlite3")
    parser.add_argument("--database", default="data/production.db")
    parser.add_argument("--output-directory", default="output/production")
    args = parser.parse_args()

    memory = DirectorMemory(args.memory_database)
    provider = (
        OllamaCreativeProvider(model=args.model, base_url=args.ollama_url)
        if args.provider == "ollama" else OfflineConceptProvider()
    )
    profile = load_character_profile(args.character)
    director = DirectorCore(memory, provider)
    asset_manager = AssetProductionManager("data/director_assets.sqlite3")
    visual_engine = VisualAssetEngine(asset_manager=asset_manager)
    orchestrator = AutonomousProductionOrchestrator(
        director, ScreenplayEngine(OfflineScreenplayProvider()),
        lead_character_profile=profile, asset_manager=asset_manager,
        asset_base=".", visual_engine=visual_engine,
        visual_output_directory="output/assets/visuals",
        animation_output_directory="output/kling",
    )
    run = orchestrator.run()
    record = ProductionRunRecorder(
        ProductionStore(args.database), args.output_directory
    ).record(run)
    character_review_path = None
    if run.episode is not None:
        character_review_path = CharacterUniverseManager().write_review_packet(
            run.episode,
            Path(args.output_directory) / f"{run.episode.episode_id}_character_review.json",
        )
    dialogue_review_path = None
    if run.screenplay is not None:
        dialogue_review_path = DialogueApprovalLedger(
            Path(args.output_directory) / f"{run.screenplay.screenplay_id}_dialogue_approval.json"
        ).save_review_packet(run.screenplay)
    print(f"Director status: {run.status}")
    print(f"Episode: {run.episode.title if run.episode else 'not created'}")
    print(f"Scenes: {len(run.direction.scenes) if run.direction else 0}")
    print(f"Shots recorded: {len(record['shot_records'])}")
    print(f"Production artifact: {record['artifact_path']}")
    if character_review_path is not None:
        print(f"Character review packet: {character_review_path}")
    if dialogue_review_path is not None:
        print(f"Dialogue approval packet: {dialogue_review_path}")
    if run.error:
        print(f"ERROR: {run.error}")
    for stage in run.stages:
        print(f"{stage.name}: {stage.status} — {stage.detail}")
    return 0 if run.status != "failed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
