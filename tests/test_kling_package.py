import json

import pytest

from modules.director.character_profiles import load_character_profile
from modules.director.kling_package import KlingPackageBuilder


def test_kling_package_contains_reference_lock_and_shots(tmp_path):
    profile = load_character_profile("aathirai")
    package = KlingPackageBuilder().build(
        profile,
        episode_id="pilot-001",
        scenes=[
            {
                "shot_id": "village-walk",
                "description": "Kichu walks through a quiet moonlit Tamil village street.",
                "motion_direction": "Slow tracking camera; braid and kurta move gently in the breeze.",
            },
            {
                "shot_id": "fear-reaction",
                "description": "Kichu hears a sound behind her and slowly turns.",
                "motion_direction": "Subtle shoulder tension, cautious head turn, restrained fear.",
            },
        ],
    )

    assert package.provider == "kling_manual_import"
    assert package.reference_image_status == "pending"
    assert len(package.shots) == 2
    assert "aathirai" in package.shots[0].prompt
    assert package.suggested_settings["aspect_ratio"] == "9:16"
    assert "No credits are spent" in package.usage_note

    target = package.write_json(tmp_path / "kling" / "pilot.json")
    exported = json.loads(target.read_text(encoding="utf-8"))
    assert exported["episode_id"] == "pilot-001"
    assert exported["shots"][1]["shot_id"] == "fear-reaction"


def test_kling_package_requires_scene_and_valid_duration():
    profile = load_character_profile("aathirai")
    builder = KlingPackageBuilder()
    with pytest.raises(ValueError, match="At least one scene"):
        builder.build(profile, episode_id="pilot", scenes=[])
    with pytest.raises(ValueError, match="5 or 10"):
        builder.build(
            profile, episode_id="pilot",
            scenes=[{"description": "She walks."}], duration_seconds=8,
        )


def test_kling_package_rejects_duplicate_shot_ids():
    profile = load_character_profile("aathirai")
    with pytest.raises(ValueError, match="Duplicate shot_id"):
        KlingPackageBuilder().build(
            profile,
            episode_id="pilot",
            scenes=[
                {"shot_id": "same", "description": "She walks."},
                {"shot_id": "same", "description": "She turns."},
            ],
        )


def test_kling_package_can_record_reference_image_path():
    profile = load_character_profile("aathirai")
    package = KlingPackageBuilder().build(
        profile,
        episode_id="pilot",
        reference_image="assets/characters/aathirai/reference.png",
        scenes=[{"description": "She looks toward the camera."}],
        duration_seconds=10,
    )
    assert package.reference_image == "assets/characters/aathirai/reference.png"
    assert package.reference_image_status == "provided_by_user"
    assert package.shots[0].duration_seconds == 10
