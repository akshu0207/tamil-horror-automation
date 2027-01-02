import json

import pytest

from modules.director.character_profiles import load_character_profile
from modules.director.google_flow_package import GoogleFlowPackageBuilder


def test_google_flow_package_contains_reference_lock_and_shots(tmp_path):
    profile = load_character_profile("aathirai")
    package = GoogleFlowPackageBuilder().build(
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

    assert package.provider == "google_flow_cli"
    assert package.reference_image_status in {"available", "pending_automatic_generation"}
    assert len(package.shots) == 2
    assert "aathirai" in package.shots[0].prompt
    assert package.suggested_settings["aspect_ratio"] == "9:16"
    assert "No credits are spent" in package.usage_note

    target = package.write_json(tmp_path / "google_flow" / "pilot.json")
    exported = json.loads(target.read_text(encoding="utf-8"))
    assert exported["episode_id"] == "pilot-001"
    assert exported["shots"][1]["shot_id"] == "fear-reaction"


def test_google_flow_package_requires_scene_and_valid_duration():
    profile = load_character_profile("aathirai")
    builder = GoogleFlowPackageBuilder()
    with pytest.raises(ValueError, match="At least one scene"):
        builder.build(profile, episode_id="pilot", scenes=[])
    with pytest.raises(ValueError, match="5 or 10"):
        builder.build(
            profile, episode_id="pilot",
            scenes=[{"description": "She walks."}], duration_seconds=8,
        )


def test_google_flow_package_rejects_duplicate_shot_ids():
    profile = load_character_profile("aathirai")
    with pytest.raises(ValueError, match="Duplicate shot_id"):
        GoogleFlowPackageBuilder().build(
            profile,
            episode_id="pilot",
            scenes=[
                {"shot_id": "same", "description": "She walks."},
                {"shot_id": "same", "description": "She turns."},
            ],
        )


def test_google_flow_package_can_record_reference_image_path():
    profile = load_character_profile("aathirai")
    package = GoogleFlowPackageBuilder().build(
        profile,
        episode_id="pilot",
        reference_image="assets/characters/aathirai/reference.png",
        scenes=[{"description": "She looks toward the camera."}],
        duration_seconds=10,
    )
    assert package.reference_image == "assets/characters/aathirai/reference.png"
    assert package.reference_image_status == "provided_by_user"
    assert package.shots[0].duration_seconds == 10


def test_google_flow_package_binds_all_on_screen_character_profiles():
    from modules.director.character_profiles import CharacterProfile
    from modules.director.models import CharacterBlueprint

    lead = load_character_profile("aathirai")
    supporting = CharacterProfile.from_blueprint(CharacterBlueprint(
        name="மாலா", role="supporting character",
        visual_identity="A 29-year-old Tamil woman with a long braid and green cotton saree.",
        personality=["protective"], voice_notes="Low, steady Tamil voice",
        character_id="mala-google_flow-test",
    ))
    package = GoogleFlowPackageBuilder().build(
        lead, episode_id="multi-cast-episode",
        character_profiles={supporting.character_id: supporting},
        scenes=[{
            "shot_id": "scene-001-shot-001",
            "description": "Aathirai and Mala stand together in an old Tamil house.",
            "motion_direction": "Slow push-in; both react naturally.",
            "character_id": lead.character_id,
            "character_ids": [lead.character_id, supporting.character_id],
        }],
    )
    shot = package.shots[0]
    assert shot.character_ids == (lead.character_id, supporting.character_id)
    assert supporting.character_id in package.character_references
    assert supporting.canonical_name in shot.prompt
    assert len(shot.reference_images) == 2


def test_google_flow_package_rejects_unknown_shot_character_profile():
    lead = load_character_profile("aathirai")
    with pytest.raises(ValueError, match="unknown character IDs"):
        GoogleFlowPackageBuilder().build(
            lead, episode_id="multi-cast-episode",
            scenes=[{
                "shot_id": "scene-001-shot-001",
                "description": "A character waits in a dark room.",
                "character_id": "missing-character",
            }],
        )
