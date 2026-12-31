"""Persist Director orchestration artefacts into the Production Manager ledger."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from modules.director.orchestrator import ProductionRun
from modules.production_manager.store import ProductionStore


class ProductionRunRecorder:
    """Bridge screenplay/direction/blueprint output into persistent operations records."""

    def __init__(self, store: ProductionStore, output_directory: str | Path = "output/production") -> None:
        self.store = store
        self.output_directory = Path(output_directory)

    def record(self, run: ProductionRun) -> dict[str, Any]:
        if run.episode is None:
            raise ValueError("Cannot persist a production run without an episode concept.")
        episode = run.episode
        episode_key = episode.episode_id
        episode_id = self.store.create_episode(episode_key, episode.title, status=run.status)
        shot_records: list[dict[str, Any]] = []

        if run.direction is not None:
            for scene in run.direction.scenes:
                for shot in scene.shots:
                    shot_key = f"{episode_key}-scene-{scene.scene_number:02d}-shot-{shot.number:02d}"
                    description = (
                        f"{shot.shot_type}; {shot.framing}; {shot.camera_movement}; "
                        f"subject: {shot.subject}; purpose: {shot.purpose}"
                    )
                    self.store.add_shot(
                        episode_id, shot_key, description, 0
                    )
                    shot_records.append({
                        "shot_key": shot_key, "scene_number": scene.scene_number,
                        "shot_number": shot.number, "credit_estimate": None,
                        "estimate_status": "pending_provider_cost_check",
                    })

        safe_key = re.sub(r"[^A-Za-z0-9_-]+", "-", episode_key).strip("-_") or "episode"
        self.output_directory.mkdir(parents=True, exist_ok=True)
        artifact_path = self.output_directory / f"{safe_key}.json"
        artifact = {
            "run": run.to_dict(),
            "production_record": {
                "episode_id": episode_id, "episode_key": episode_key,
                "shot_records": shot_records,
                "artifact_path": str(artifact_path),
            },
            "limitations": [
                "An offline screenplay provider creates a structural scaffold, not a final polished script.",
                "Shot credit estimates remain pending until current provider settings are checked.",
                "The run is not ready for generation until asset rights and continuity checks pass.",
            ],
        }
        artifact_path.write_text(
            json.dumps(artifact, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return artifact["production_record"]
