import json

import pytest

from modules.director.character_profiles import load_character_profile, CharacterProfile


def test_aathirai_profile_loads_from_repository():
    profile = load_character_profile("aathirai")
    assert profile.canonical_name == "ஆதிரை"
    assert profile.nickname == "கிச்சு"
    assert profile.nickname_romanized == "Kichu"
    assert profile.age == 22
    assert profile.visual_identity["style"].startswith("Cinematic 3D anime")
    assert profile.production_status["final_reference_image"] == "pending"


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
