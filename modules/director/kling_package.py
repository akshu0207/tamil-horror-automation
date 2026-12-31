"""Build manual-import Kling shot packages without making paid API calls."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
import argparse
from typing import Any, Iterable

from modules.director.character_consistency import CharacterConsistencyEngine
from modules.director.character_profiles import CharacterProfile, load_character_profile


@dataclass(frozen=True)
class KlingShot:
    shot_id: str
    duration_seconds: int
    prompt: str
    negative_prompt: str
    motion_direction: str


@dataclass(frozen=True)
class KlingPackage:
    schema_version: int
    provider: str
    episode_id: str
    character_id: str
    reference_image: str | None
    reference_image_status: str
    suggested_settings: dict[str, Any]
    character_reference: dict[str, Any]
    shots: tuple[KlingShot, ...]
    usage_note: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def write_json(self, output_path: str | Path) -> Path:
        target = Path(output_path).expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return target


class KlingPackageBuilder:
    """Prepare a ready-to-use prompt package for manual Kling UI generation.

    This is deliberately not an API client. It never logs in, submits jobs,
    spends credits, downloads media, or assumes account-specific model settings.
    """

    def __init__(self, consistency_engine: CharacterConsistencyEngine | None = None) -> None:
        self.consistency_engine = consistency_engine or CharacterConsistencyEngine()

    def build(
        self,
        profile: CharacterProfile,
        *,
        episode_id: str,
        scenes: Iterable[dict[str, Any]],
        reference_image: str | None = None,
        duration_seconds: int = 5,
    ) -> KlingPackage:
        if not episode_id.strip():
            raise ValueError("episode_id is required.")
        if duration_seconds not in {5, 10}:
            raise ValueError("Kling draft shot duration must be 5 or 10 seconds.")
        scene_list = list(scenes)
        if not scene_list:
            raise ValueError("At least one scene is required.")

        spec = self.consistency_engine.build_reference_spec(profile)
        shots: list[KlingShot] = []
        seen_ids: set[str] = set()
        for index, scene in enumerate(scene_list, start=1):
            if not isinstance(scene, dict):
                raise ValueError(f"Scene {index} must be an object.")
            shot_id = str(scene.get("shot_id", f"shot-{index:02d}")).strip()
            description = str(scene.get("description", "")).strip()
            motion = str(scene.get("motion_direction", "Natural, restrained cinematic movement.")).strip()
            if not shot_id or not description or not motion:
                raise ValueError(f"Scene {index} needs shot_id, description, and motion_direction.")
            if shot_id in seen_ids:
                raise ValueError(f"Duplicate shot_id: {shot_id}")
            seen_ids.add(shot_id)
            prompt = self.consistency_engine.build_shot_prompt(
                profile,
                f"{description} Performance and movement: {motion}",
                episode_id=episode_id,
            )
            audit = self.consistency_engine.audit_shot_prompt(
                profile, prompt, episode_id=episode_id
            )
            if not audit.passed:
                raise ValueError(
                    f"Shot {shot_id} failed character consistency audit: "
                    + ", ".join(audit.missing_anchors)
                )
            shots.append(KlingShot(
                shot_id=shot_id,
                duration_seconds=duration_seconds,
                prompt=prompt,
                negative_prompt=spec.negative_prompt,
                motion_direction=motion,
            ))

        return KlingPackage(
            schema_version=1,
            provider="kling_manual_import",
            episode_id=episode_id,
            character_id=profile.character_id,
            reference_image=reference_image,
            reference_image_status="provided_by_user" if reference_image else "pending",
            suggested_settings={
                "mode": "image_to_video",
                "aspect_ratio": "9:16",
                "quality": "draft_or_lowest_available",
                "duration_seconds": duration_seconds,
                "sound_generation": False,
                "note": "Suggestions only; verify current options and credit cost in your Kling account before generation.",
            },
            character_reference=spec.to_dict(),
            shots=tuple(shots),
            usage_note=(
                "Manual-import prompt package only. Add the approved original character "
                "reference image in Kling before generating. Use the prepared prompts; verify the "
                "current model, duration, credit cost, and commercial-use terms. "
                "No credits are spent by this exporter."
            ),
        )



def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export a manual-import Kling shot package; no credits are spent."
    )
    parser.add_argument("--character", default="aathirai")
    parser.add_argument("--episode-id", required=True)
    parser.add_argument("--scenes", required=True, help="UTF-8 JSON file containing a scenes array")
    parser.add_argument("--output", default="output/kling/kling_package.json")
    parser.add_argument("--reference-image", help="Optional path to the approved original reference image")
    parser.add_argument("--duration", type=int, choices=(5, 10), default=5)
    args = parser.parse_args()

    scene_file = Path(args.scenes).expanduser()
    payload = json.loads(scene_file.read_text(encoding="utf-8-sig"))
    if not isinstance(payload, dict) or not isinstance(payload.get("scenes"), list):
        raise ValueError("Scenes file must be a JSON object containing a scenes array.")
    profile = load_character_profile(args.character)
    package = KlingPackageBuilder().build(
        profile,
        episode_id=args.episode_id,
        scenes=payload["scenes"],
        reference_image=args.reference_image,
        duration_seconds=args.duration,
    )
    output = package.write_json(args.output)
    print(f"KLING PACKAGE EXPORTED: {output}")
    print(f"SHOTS: {len(package.shots)}")
    print(f"REFERENCE IMAGE: {package.reference_image_status}")
    print("No Kling credits were spent.")


if __name__ == "__main__":
    main()
