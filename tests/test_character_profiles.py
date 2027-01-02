import json
from pathlib import Path

import pytest

from modules.director.character_profiles import load_character_profile, CharacterProfile


def test_aathirai_profile_loads_from_repository():
    profile = load_character_profile("aathirai")
    assert profile.canonical_name == "ஆதிரை"
    assert profile.nickname == "கிச்சு"
    assert profile.nickname_romanized == "Kichu"
    assert profile.nickname_origin == "Given affectionately by her family."
    assert profile.age == 22
    assert profile.visual_identity["style"].startswith("Cinematic 3D anime")
    assert profile.production_status["final_reference_image"] == "approved_master_reference_local"


def test_profile_loader_rejects_path_traversal(tmp_path):
    with pytest.raises(ValueError, match="file-safe"):
        load_character_profile("../aathirai", tmp_path)


def test_profile_loader_rejects_filename_id_mismatch(tmp_path):
    profile = {
        "character_id": "someone-else",
        "canonical_name": "ஆதிரை",
        "romanized_name": "Aathirai",
        "nickname": "கிச்சு",
        "nickname_romanized": "Kichu",
        "nickname_origin": "Family nickname",
        "age": 22,
        "language": {},
        "personality": {},
        "visual_identity": {},
        "performance_rules": ["stay consistent"],
        "story_rules": {},
        "visual_reference": {},
        "production_status": {},
    }
    (tmp_path / "aathirai.json").write_text(json.dumps(profile), encoding="utf-8")
    with pytest.raises(ValueError, match="does not match"):
        load_character_profile("aathirai", tmp_path)


def test_profile_rejects_missing_required_fields():
    with pytest.raises(ValueError, match="missing fields"):
        CharacterProfile.from_dict({"character_id": "aathirai"})


def test_profile_converts_to_stable_director_character_blueprint():
    profile = load_character_profile("aathirai")
    character = profile.to_blueprint()

    assert character.character_id == "aathirai"
    assert character.name == "ஆதிரை"
    assert "Kichu" in character.backstory
    assert "Given affectionately by her family." in character.backstory
    assert "curious and drawn to unanswered questions" in character.personality
    assert "Cinematic 3D anime" in character.visual_identity
    assert "Natural, conversational contemporary Tamil" in character.voice_notes


def test_profile_application_replaces_only_episode_lead(tmp_path):
    from modules.director.models import CharacterBlueprint, EpisodePitch

    profile = load_character_profile("aathirai")
    supporting = CharacterBlueprint("நிலா", "friend", "short hair")
    episode = EpisodePitch(
        title="Test", genre="drama", logline="ஒரு கதை", premise="ஒரு சோதனை",
        characters=[CharacterBlueprint("Temporary Lead", "protagonist", "temporary"), supporting],
    )

    bound = profile.apply_to_episode(episode)
    assert bound.episode_id == episode.episode_id
    assert bound.characters[0].character_id == "aathirai"
    assert bound.characters[0].name == "ஆதிரை"
    assert bound.characters[1] == supporting
    assert episode.characters[0].name == "Temporary Lead"

def test_aathirai_reference_image_is_committed_and_registered():
    profile = load_character_profile("aathirai")
    asset_path = profile.visual_reference["asset_path"]
    repository_root = Path(__file__).resolve().parents[1]

    assert asset_path == "assets/characters/aathirai/approved-master-reference.png"
    assert (repository_root / "assets/characters/aathirai/reference-sheet.jpg").is_file()
    assert profile.production_status["final_reference_image"] == "approved_master_reference_local"



def test_generated_character_profile_is_persisted_and_reloadable(tmp_path):
    from modules.director.models import CharacterBlueprint
    from modules.director.character_profiles import save_generated_character_profile

    character = CharacterBlueprint(
        name="மாலா", role="supporting lead",
        visual_identity="A 28-year-old Tamil woman with a short curly braid and rust-red cotton saree.",
        personality=["observant", "protective"], voice_notes="Low, steady Tamil voice",
        backstory="She runs the village library.", character_id="mala-test",
    )
    profile = save_generated_character_profile(character, tmp_path / "generated")
    loaded = load_character_profile("mala-test", tmp_path)
    assert loaded.canonical_name == "மாலா"
    assert loaded.visual_reference["status"] == "pending_automatic_generation"
    assert "village library" in loaded.story_rules["backstory"]
    assert profile.character_id == loaded.character_id


def test_generated_character_visual_identity_becomes_consistency_anchors():
    from modules.director.character_profiles import CharacterProfile
    from modules.director.models import CharacterBlueprint
    from modules.director.character_consistency import CharacterConsistencyEngine

    profile = CharacterProfile.from_blueprint(CharacterBlueprint(
        name="மாலா", role="supporting",
        visual_identity="A 28-year-old Tamil woman with warm brown skin, a short braid and a rust-red cotton saree.",
        character_id="mala-anchors",
    ))
    spec = CharacterConsistencyEngine().build_reference_spec(profile)
    assert any("warm brown skin" in anchor for anchor in spec.immutable_anchors)
    assert any("short braid" in anchor for anchor in spec.immutable_anchors)


def test_generated_character_profile_rejects_unsafe_identifier(tmp_path):
    from modules.director.character_profiles import save_generated_character_profile
    from modules.director.models import CharacterBlueprint

    character = CharacterBlueprint(
        name="Unsafe", role="supporting", visual_identity="Original design",
        character_id="../escape",
    )
    with pytest.raises(ValueError, match="file-safe"):
        save_generated_character_profile(character, tmp_path)

def test_aathirai_reference_resolution_prefers_approved_master_over_legacy_fallback(tmp_path):
    from modules.director.character_profiles import resolve_character_reference_path

    approved = tmp_path / "assets/characters/aathirai/approved-master-reference.png"
    legacy = tmp_path / "assets/characters/aathirai/reference-sheet.jpg"
    approved.parent.mkdir(parents=True)
    approved.write_bytes(b"approved-master")
    legacy.write_bytes(b"legacy-reference")

    profile = load_character_profile("aathirai")
    resolved = resolve_character_reference_path(profile, tmp_path)

    assert resolved == "assets/characters/aathirai/approved-master-reference.png"


def test_aathirai_reference_resolution_falls_back_when_approved_master_is_missing(tmp_path):
    from modules.director.character_profiles import resolve_character_reference_path

    legacy = tmp_path / "assets/characters/aathirai/reference-sheet.jpg"
    legacy.parent.mkdir(parents=True)
    legacy.write_bytes(b"legacy-reference")

    profile = load_character_profile("aathirai")
    resolved = resolve_character_reference_path(profile, tmp_path)

    assert resolved == "assets/characters/aathirai/reference-sheet.jpg"


def test_tamil_numeric_and_spelled_ages_are_extracted_from_role_and_description():
    from modules.director.character_profiles import CharacterProfile
    from modules.director.models import CharacterBlueprint

    tamil_age_word = "\u0bb5\u0baf\u0ba4\u0bc1"
    mukilan = CharacterProfile.from_blueprint(CharacterBlueprint(
        name="\u0bae\u0bc1\u0b95\u0bbf\u0bb2\u0ba9\u0bcd",
        role="\u0bb5\u0b9a\u0ba8\u0bcd\u0ba4\u0bbf\u0baf\u0bcd\u0ba9 \u0baa\u0ba4\u0bbf\u0ba9\u0bcd\u0bae\u0bc2\u0ba9\u0bcd\u0bb1\u0bc1 " + tamil_age_word,
        visual_identity="\u0b92\u0bb2\u0bcd\u0bb2\u0bbf\u0baf\u0bbe\u0ba9 \u0b89\u0b9f\u0bb2\u0bcd; \u0bae\u0b99\u0bcd\u0b95\u0bbf\u0baf \u0b9a\u0bc6\u0b99\u0bcd\u0b95\u0bb2\u0bcd \u0ba8\u0bbf\u0bb1 \u0b9f\u0bbf-\u0bb7\u0bb0\u0bcd\u0b9f\u0bcd.",
        character_id="mukilan-age-test",
    ))
    vasanthi = CharacterProfile.from_blueprint(CharacterBlueprint(
        name="\u0bb5\u0b9a\u0ba8\u0bcd\u0ba4\u0bbf",
        role="\u0bb5\u0bbe\u0b9f\u0b95\u0bc8 \u0bb5\u0bc0\u0b9f\u0bc1 \u0b89\u0ba4\u0bb5\u0bbf\u0baf\u0bbe\u0bb3\u0bb0\u0bcd",
        visual_identity="39 " + tamil_age_word + "; \u0b95\u0bc1\u0b9f\u0bcd\u0b9f\u0bc8\u0baf\u0bbe\u0ba9 \u0b89\u0b9f\u0bb2\u0bcd.",
        character_id="vasanthi-age-test",
    ))

    assert mukilan.age == 13
    assert "adolescent" in mukilan.visual_identity["age_presentation"]
    assert vasanthi.age == 39


def test_shot_prompt_keeps_full_tamil_visual_identity_and_never_ages_up_a_minor():
    from modules.director.character_profiles import CharacterProfile
    from modules.director.models import CharacterBlueprint
    from modules.director.character_consistency import CharacterConsistencyEngine

    description = "\u0b92\u0bb2\u0bcd\u0bb2\u0bbf\u0baf\u0bbe\u0ba9 \u0b89\u0b9f\u0bb2\u0bcd; \u0bae\u0b99\u0bcd\u0b95\u0bbf\u0baf \u0b9a\u0bc6\u0b99\u0bcd\u0b95\u0bb2\u0bcd \u0ba8\u0bbf\u0bb1 \u0b9f\u0bbf-\u0bb7\u0bb0\u0bcd\u0b9f\u0bcd."
    profile = CharacterProfile.from_blueprint(CharacterBlueprint(
        name="\u0bae\u0bc1\u0b95\u0bbf\u0bb2\u0ba9\u0bcd",
        role="\u0baa\u0ba4\u0bbf\u0ba9\u0bcd\u0bae\u0bc2\u0ba9\u0bcd\u0bb1\u0bc1 \u0bb5\u0baf\u0ba4\u0bc1",
        visual_identity=description,
        character_id="mukilan-prompt-test",
    ))
    prompt = CharacterConsistencyEngine().build_shot_prompt(
        profile, "He looks toward the doorway.", episode_id="minor-age-test"
    )

    assert profile.age == 13
    assert description in prompt
    assert "13-year-old adolescent; never age up" in prompt
    assert "young adult" not in prompt


def test_stale_age_presentation_does_not_override_tamil_source_age():
    from modules.director.character_profiles import CharacterProfile
    from modules.director.models import CharacterBlueprint

    description = "39 \\u0bb5\\u0baf\\u0ba4\\u0bc1; \\u0b95\\u0bc1\\u0b9f\\u0bcd\\u0b9f\\u0bc8\\u0baf\\u0bbe\\u0ba9 \\u0b89\\u0b9f\\u0bb2\\u0bcd."
    visual = json.dumps({
        "description": description,
        "age_presentation": "25-year-old adult presentation; preserve age.",
    }, ensure_ascii=False)
    profile = CharacterProfile.from_blueprint(CharacterBlueprint(
        name="Vasanthi", role="rental broker",
        visual_identity=visual, character_id="vasanthi-stale-age-test",
    ))

    assert profile.age == 39
