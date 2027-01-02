"""Build Google Flow shot packages without making provider calls."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
import argparse
from typing import Any, Iterable

from modules.director.character_consistency import CharacterConsistencyEngine
from modules.director.character_profiles import (
    CharacterProfile, load_character_profile, resolve_character_reference_path,
)


@dataclass(frozen=True)
class GoogleFlowShot:
    shot_id: str
    duration_seconds: int
    prompt: str
    negative_prompt: str
    motion_direction: str
    character_ids: tuple[str, ...] = ()
    reference_images: tuple[str, ...] = ()


@dataclass(frozen=True)
class GoogleFlowPackage:
    schema_version: int
    provider: str
    episode_id: str
    character_id: str
    reference_image: str | None
    reference_image_status: str
    suggested_settings: dict[str, Any]
    character_reference: dict[str, Any]
    shots: tuple[GoogleFlowShot, ...]
    usage_note: str
    character_references: dict[str, dict[str, Any]] = field(default_factory=dict)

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


class GoogleFlowPackageBuilder:
    """Prepare a provider-neutral shot package for Google Flow command export.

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
        character_profiles: dict[str, CharacterProfile] | None = None,
    ) -> GoogleFlowPackage:
        if not episode_id.strip():
            raise ValueError("episode_id is required.")
        if duration_seconds not in {5, 10}:
            raise ValueError("Shot duration must be 5 or 10 seconds.")
        scene_list = list(scenes)
        if not scene_list:
            raise ValueError("At least one scene is required.")

        profiles = {profile.character_id: profile}
        profiles.update(character_profiles or {})
        specs = {
            character_id: self.consistency_engine.build_reference_spec(item)
            for character_id, item in profiles.items()
        }
        reference_paths = {
            character_id: resolve_character_reference_path(item)
            for character_id, item in profiles.items()
        }
        if reference_image:
            reference_paths[profile.character_id] = reference_image

        def reference_status(character_id: str) -> str:
            value = reference_paths.get(character_id)
            if not value:
                return "pending_automatic_generation"
            path = Path(value)
            if not path.is_absolute():
                path = Path(__file__).resolve().parents[2] / path
            return "available" if path.is_file() else "pending_automatic_generation"

        shots: list[GoogleFlowShot] = []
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
            primary_id = str(scene.get("character_id") or profile.character_id)
            character_ids = [str(value) for value in scene.get("character_ids", [primary_id])]
            if primary_id not in character_ids:
                character_ids.insert(0, primary_id)
            if len(set(character_ids)) != len(character_ids):
                raise ValueError(f"Shot {shot_id} contains duplicate character IDs.")
            unknown = [value for value in character_ids if value not in profiles]
            if unknown:
                raise ValueError(f"Shot {shot_id} references unknown character IDs: {unknown}")
            prompt_parts = []
            reference_images = []
            for character_id in character_ids:
                character_profile = profiles[character_id]
                character_prompt = self.consistency_engine.build_shot_prompt(
                    character_profile,
                    f"{description} Performance and movement: {motion}",
                    episode_id=episode_id,
                )
                audit = self.consistency_engine.audit_shot_prompt(
                    character_profile, character_prompt, episode_id=episode_id
                )
                if not audit.passed:
                    raise ValueError(
                        f"Shot {shot_id} failed character consistency audit for {character_id}: "
                        + ", ".join(audit.missing_anchors)
                    )
                prompt_parts.append(character_prompt)
                reference_path = reference_paths.get(character_id)
                if reference_path:
                    reference_images.append(reference_path)
            shots.append(GoogleFlowShot(
                shot_id=shot_id,
                duration_seconds=duration_seconds,
                prompt="\n\nADDITIONAL ON-SCREEN CHARACTER IDENTITY:\n".join(prompt_parts),
                negative_prompt="; ".join(dict.fromkeys(specs[value].negative_prompt for value in character_ids)),
                motion_direction=motion,
                character_ids=tuple(character_ids),
                reference_images=tuple(reference_images),
            ))

        return GoogleFlowPackage(
            schema_version=1,
            provider="google_flow_cli",
            episode_id=episode_id,
            character_id=profile.character_id,
            reference_image=reference_paths.get(profile.character_id),
            reference_image_status=(
                "provided_by_user" if reference_image else reference_status(profile.character_id)
            ),
            suggested_settings={
                "mode": "image_to_video",
                "aspect_ratio": "9:16",
                "quality": "draft_or_lowest_available",
                "duration_seconds": duration_seconds,
                "sound_generation": False,
                "note": "Suggestions only; verify current model options, duration and credit quote in Google Flow before generation.",
            },
            character_reference=specs[profile.character_id].to_dict(),
            character_references={
                character_id: {
                    **specs[character_id].to_dict(),
                    "reference_image": reference_paths.get(character_id),
                    "reference_image_status": reference_status(character_id),
                }
                for character_id in profiles
            },
            shots=tuple(shots),
            usage_note=(
                "Manual-import prompt package only. Add the matching reference image for every "
                "on-screen character in Google Flow when available. Use the prepared prompts; verify the "
                "current model, duration, credit cost, and commercial-use terms. "
                "No credits are spent by this exporter."
            ),
        )



def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export a manual-import Google Flow shot package; no credits are spent."
    )
    parser.add_argument("--character", default="aathirai")
    parser.add_argument("--episode-id", required=True)
    parser.add_argument("--scenes", required=True, help="UTF-8 JSON file containing a scenes array")
    parser.add_argument("--output", default="output/google_flow/google_flow_package.json")
    parser.add_argument("--reference-image", help="Optional path to the approved original reference image")
    parser.add_argument("--duration", type=int, choices=(5, 10), default=5)
    args = parser.parse_args()

    scene_file = Path(args.scenes).expanduser()
    payload = json.loads(scene_file.read_text(encoding="utf-8-sig"))
    if not isinstance(payload, dict) or not isinstance(payload.get("scenes"), list):
        raise ValueError("Scenes file must be a JSON object containing a scenes array.")
    profile = load_character_profile(args.character)
    package = GoogleFlowPackageBuilder().build(
        profile,
        episode_id=args.episode_id,
        scenes=payload["scenes"],
        reference_image=args.reference_image,
        duration_seconds=args.duration,
    )
    output = package.write_json(args.output)
    print(f"GOOGLE FLOW PACKAGE EXPORTED: {output}")
    print(f"SHOTS: {len(package.shots)}")
    print(f"REFERENCE IMAGE: {package.reference_image_status}")
    print("No Google Flow credits were spent.")


if __name__ == "__main__":
    main()
