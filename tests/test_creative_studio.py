from modules.director.character_profiles import load_character_profile
from modules.director.core import DirectorCore, OfflineConceptProvider
from modules.director.memory import DirectorMemory
from modules.director.screenplay_engine import OfflineScreenplayProvider, ScreenplayEngine
from modules.director.creative_studio import build_creative_studio_brief


def test_creative_brief_contains_scene_cards_and_serial_arc(tmp_path):
    pitch = DirectorCore(DirectorMemory(tmp_path / "memory.db"), OfflineConceptProvider()).create_next_pitch()
    screenplay = ScreenplayEngine(OfflineScreenplayProvider()).create(pitch)
    brief = build_creative_studio_brief(screenplay)
    assert len(brief["scene_cards"]) == len(screenplay.scenes)
    assert brief["opening_hook"] == screenplay.hook
    assert brief["suspense_and_serial_arc"]["ending_bridge"] == screenplay.ending
    # Creative preparation is autonomous; the only human checkpoint is final-video review.
    assert brief["human_review_required"] is False


def test_creative_brief_preserves_canonical_character_guardrails(tmp_path):
    pitch = DirectorCore(DirectorMemory(tmp_path / "memory.db"), OfflineConceptProvider()).create_next_pitch()
    profile = load_character_profile("aathirai")
    episode = profile.apply_to_episode(pitch)
    screenplay = ScreenplayEngine(OfflineScreenplayProvider()).create(episode)
    brief = build_creative_studio_brief(screenplay, profile)
    bible = brief["character_continuity_bible"]
    assert bible["canonical_name"] == profile.canonical_name
    assert bible["performance_rules"] == list(profile.performance_rules)
    assert "automated continuity checks" in bible["continuity_instruction"]


def test_dialogue_review_reports_script_counts_without_claiming_language_quality(tmp_path):
    pitch = DirectorCore(DirectorMemory(tmp_path / "memory.db"), OfflineConceptProvider()).create_next_pitch()
    screenplay = ScreenplayEngine(OfflineScreenplayProvider()).create(pitch)
    brief = build_creative_studio_brief(screenplay)
    review = brief["dialogue_review"]
    assert review["line_count"] > 0
    assert review["tamil_script_lines"] + review["other_script_or_mixed_lines"] == review["line_count"]
    assert any("does not validate grammar" in item for item in brief["limitations"])
