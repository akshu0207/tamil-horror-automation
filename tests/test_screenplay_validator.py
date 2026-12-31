import pytest

from modules.director.continuity import CanonicalCharacter, ContinuityStore, WorldProfile
from modules.director.core import DirectorCore, OfflineConceptProvider
from modules.director.memory import DirectorMemory
from modules.director.screenplay import DialogueLine, Screenplay, ScreenplayScene
from modules.director.screenplay_engine import OfflineScreenplayProvider, ScreenplayEngine
from modules.director.screenplay_validator import ScreenplayValidator


def make_pitch(tmp_path):
    memory = DirectorMemory(tmp_path / "director.sqlite3")
    return DirectorCore(memory, OfflineConceptProvider()).create_next_pitch()


def make_screenplay(pitch, speaker=None, scene_number=1):
    name = speaker or pitch.characters[0].name
    return Screenplay(
        episode_id=pitch.episode_id, title=pitch.title, genre=pitch.genre,
        language=pitch.language, hook="A new question appears.",
        ending="The immediate conflict is resolved.",
        scenes=[ScreenplayScene(
            scene_number, "உள். வீடு - இரவு", "The character notices a clue.",
            "Unease turns into curiosity.", "Slow close-up.",
            dialogue=[DialogueLine(name, "இது என்ன?")],
        )],
    )


def test_validator_accepts_valid_screenplay(tmp_path):
    pitch = make_pitch(tmp_path)
    report = ScreenplayValidator().validate(pitch, make_screenplay(pitch))
    assert report.is_valid
    assert report.errors == []


def test_validator_rejects_unknown_dialogue_speaker(tmp_path):
    pitch = make_pitch(tmp_path)
    report = ScreenplayValidator().validate(
        pitch, make_screenplay(pitch, speaker="Unregistered Person")
    )
    assert not report.is_valid
    assert any(issue.code == "unknown_dialogue_speaker" for issue in report.errors)


def test_validator_rejects_non_sequential_scene_numbers(tmp_path):
    pitch = make_pitch(tmp_path)
    report = ScreenplayValidator().validate(pitch, make_screenplay(pitch, scene_number=3))
    assert any(issue.code == "scene_number_sequence" for issue in report.errors)


def test_validator_rejects_registered_character_identity_change(tmp_path):
    pitch = make_pitch(tmp_path)
    store = ContinuityStore(tmp_path / "director.sqlite3")
    world = WorldProfile("நிலா உலகம்", "ஒரு கற்பனை உலகம்")
    store.create_world(world)
    lead = pitch.characters[0]
    store.register_character(CanonicalCharacter(
        character_id="canon-lead", world_id=world.world_id, name=lead.name,
        role=lead.role, appearance="A deliberately different canonical appearance",
        personality=lead.personality, voice_identity=lead.voice_notes,
        backstory=lead.backstory,
    ))

    report = ScreenplayValidator().validate(
        pitch, make_screenplay(pitch), continuity_store=store, world_id=world.world_id
    )
    assert not report.is_valid
    assert any(
        issue.code == "canonical_character_mismatch" and "appearance" in issue.message
        for issue in report.errors
    )


def test_engine_blocks_unknown_speaker_before_returning_screenplay(tmp_path):
    pitch = make_pitch(tmp_path)

    class InvalidProvider:
        def generate_screenplay(self, episode, *, continuity_context=""):
            return make_screenplay(episode, speaker="A character who does not exist")

    with pytest.raises(ValueError, match="not declared in the episode pitch"):
        ScreenplayEngine(InvalidProvider()).create(pitch)


def test_validator_requires_store_for_world_bound_validation(tmp_path):
    pitch = make_pitch(tmp_path)
    report = ScreenplayValidator().validate(
        pitch, make_screenplay(pitch), world_id="missing-store"
    )
    assert not report.is_valid
    assert report.errors[0].code == "missing_continuity_store"
