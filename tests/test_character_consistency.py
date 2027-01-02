import pytest

from modules.director.character_consistency import (
    CharacterConsistencyEngine,
    CharacterVariation,
)
from modules.director.character_profiles import load_character_profile


def test_reference_spec_contains_stable_visual_anchors():
    profile = load_character_profile("aathirai")
    spec = CharacterConsistencyEngine().build_reference_spec(profile)

    assert spec.character_id == "aathirai"
    assert spec.age == 22
    assert any("oval face" in anchor for anchor in spec.immutable_anchors)
    assert any("Warm brown" in anchor for anchor in spec.immutable_anchors)
    assert any("braid" in anchor for anchor in spec.immutable_anchors)
    assert "indigo cotton kurta" in spec.canonical_outfit
    assert spec.reference_image_status == "generated_reference_sheet"


def test_shot_prompt_preserves_identity_and_scene_action():
    profile = load_character_profile("aathirai")
    engine = CharacterConsistencyEngine()
    prompt = engine.build_shot_prompt(
        profile, "Kichu turns toward a strange sound in a moonlit street",
        episode_id="episode-001",
    )

    result = engine.audit_shot_prompt(profile, prompt, episode_id="episode-001")
    assert result.passed
    assert result.missing_anchors == ()
    assert "moonlit street" in prompt
    assert "Do not redesign" in prompt


def test_shot_audit_detects_missing_identity_anchors():
    profile = load_character_profile("aathirai")
    result = CharacterConsistencyEngine().audit_shot_prompt(
        profile, "A young woman walks through a village.", episode_id="episode-002"
    )

    assert not result.passed
    assert "aathirai" in result.missing_anchors


def test_approved_wardrobe_variation_changes_only_outfit():
    profile = load_character_profile("aathirai")
    engine = CharacterConsistencyEngine()
    variation = CharacterVariation(
        outfit_description="dark green raincoat over her usual kurta",
        reason="Heavy monsoon scene",
        episode_id="episode-003",
    )
    prompt = engine.build_shot_prompt(
        profile, "She runs through heavy rain.", episode_id="episode-003",
        variation=variation,
    )

    assert "dark green raincoat" in prompt
    assert "This changes clothing only" in prompt
    assert "face, facial anatomy, skin tone, eye shape, hair silhouette" in prompt


def test_wardrobe_variation_cannot_leak_between_episodes():
    profile = load_character_profile("aathirai")
    variation = CharacterVariation("red jacket", "festival scene", "episode-A")

    with pytest.raises(ValueError, match="different episode"):
        CharacterConsistencyEngine().build_shot_prompt(
            profile, "She enters the house.", episode_id="episode-B",
            variation=variation,
        )


def test_reference_spec_is_serializable():
    profile = load_character_profile("aathirai")
    payload = CharacterConsistencyEngine().build_reference_spec(profile).to_dict()

    assert payload["character_id"] == "aathirai"
    assert isinstance(payload["immutable_anchors"], tuple)
    assert payload["generation_prompt"]



def test_aathirai_shot_prompt_uses_style_only_benchmark_and_single_braid_canon():
    profile = load_character_profile("aathirai")
    engine = CharacterConsistencyEngine()
    spec = engine.build_reference_spec(profile)
    prompt = engine.build_shot_prompt(
        profile, "She slowly turns toward the sound.", episode_id="episode-benchmark",
    )

    assert spec.reference_video_path == "assets/characters/aathirai/visual-benchmark-first-flow.mp4"
    assert "creator-selected first Flow clip" not in prompt
    assert "STYLE-ONLY BENCHMARK RULE" in prompt
    assert "wording and any visible text are explicitly excluded" in prompt
    assert "NO-ON-SCREEN-TEXT LOCK" in prompt
    assert "captions, subtitles, title cards, logos" in prompt
    assert "exactly one single long black braid" in prompt
    assert "never twin braids" in prompt

@pytest.mark.parametrize("bad_style", [
    "Cinematic 3D anime with natural human prroportions.",
    "Cinematic 3D anime with natural human prroportionss.",
    "Cinematic 3D anime with natural human proportions and reestrained stylisation.",
])
def test_shot_prompt_normalizes_misspelled_proportions(bad_style):
    from dataclasses import replace

    profile = load_character_profile("aathirai")
    visual = {**profile.visual_identity, "style": bad_style}
    malformed_profile = replace(profile, visual_identity=visual)
    prompt = CharacterConsistencyEngine().build_shot_prompt(
        malformed_profile, "She turns toward the sound.", episode_id="episode-typo",
    )

    assert "natural human proportions" in prompt
    assert "prroportions" not in prompt
    assert "reestrained" not in prompt
    assert "restrained stylisation" in prompt
