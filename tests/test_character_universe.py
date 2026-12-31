import json

import pytest

from modules.director.character_universe import CharacterUniverseManager
from modules.director.models import CharacterBlueprint, EpisodePitch


def make_episode(title, characters):
    return EpisodePitch(
        title=title, genre="horror", logline="ஒரு மர்மம்", premise="ஒரு இரவு",
        characters=characters,
    )


def test_new_cast_is_classified_and_requires_human_approval(tmp_path):
    lead = CharacterBlueprint("ஆதிரை", "protagonist", "indigo kurta", character_id="aathirai")
    friend = CharacterBlueprint("நிலா", "friend", "green saree", character_id="nila")
    extra = CharacterBlueprint("காவலர்", "background extra", "uniform", character_id="guard")
    episode = make_episode("இரவு", [lead, friend, extra])

    plan = CharacterUniverseManager(tmp_path).plan_cast(episode)
    assert [item.category for item in plan.entries] == [
        "main_recurring", "one_time", "background_extra"
    ]
    assert all(item.review_required for item in plan.entries)
    assert all(item.canon_status == "awaiting_human_approval" for item in plan.entries)


def test_known_profile_is_reused_without_new_approval_packet(tmp_path):
    (tmp_path / "aathirai.json").write_text("{}", encoding="utf-8")
    lead = CharacterBlueprint("ஆதிரை", "protagonist", "canonical", character_id="aathirai")
    episode = make_episode("இரவு", [lead])

    manager = CharacterUniverseManager(tmp_path)
    plan = manager.plan_cast(episode)
    packet = manager.build_review_packet(episode, plan)
    assert plan.entries[0].canon_status == "existing_canon"
    assert not plan.entries[0].review_required
    assert packet["new_character_proposals"] == []


def test_repeat_appearance_promotes_supporting_character_to_recurring(tmp_path):
    nila = CharacterBlueprint("நிலா", "friend", "green saree", character_id="nila")
    earlier = make_episode("முதல் இரவு", [nila])
    current = make_episode("இரண்டாம் இரவு", [nila])

    entry = CharacterUniverseManager(tmp_path).plan_cast(current, [earlier]).entries[0]
    assert entry.appearances == 2
    assert entry.category == "supporting_recurring"


def test_review_packet_is_utf8_json_and_never_auto_approves(tmp_path):
    lead = CharacterBlueprint("ஆதிரை", "protagonist", "indigo kurta", character_id="aathirai")
    episode = make_episode("இரவு", [lead])
    target = CharacterUniverseManager(tmp_path / "canon").write_review_packet(
        episode, tmp_path / "review" / "cast.json"
    )

    packet = json.loads(target.read_text(encoding="utf-8"))
    proposal = packet["new_character_proposals"][0]
    assert proposal["canonical_name"] == "ஆதிரை"
    assert proposal["approval"]["status"] == "pending_human_review"
    assert proposal["visual_reference"]["status"] == "not_generated"
    assert proposal["voice_reference"]["status"] == "not_generated"


def test_duplicate_character_ids_are_rejected(tmp_path):
    first = CharacterBlueprint("A", "friend", "look", character_id="same")
    second = CharacterBlueprint("B", "friend", "look", character_id="same")
    episode = make_episode("இரவு", [first, second])

    with pytest.raises(ValueError, match="Duplicate character ID"):
        CharacterUniverseManager(tmp_path).plan_cast(episode)
