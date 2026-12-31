import pytest

from modules.director.core import DirectorCore, GenrePolicy, OfflineConceptProvider
from modules.director.memory import DirectorMemory
from modules.director.models import CharacterBlueprint, EpisodePitch


def test_genre_policy_selects_least_recent_supported_genre():
    policy = GenrePolicy()
    assert policy.choose(["horror", "horror", "mystery"]) == "comedy"


def test_director_creates_pitch_and_persists_episode_and_character(tmp_path):
    memory = DirectorMemory(tmp_path / "director.sqlite3")
    director = DirectorCore(memory, OfflineConceptProvider())

    pitch = director.create_next_pitch()

    assert pitch.title
    assert pitch.genre == "horror"
    assert memory.title_exists(pitch.title)
    assert memory.get_character(pitch.characters[0].name) == pitch.characters[0]
    assert memory.recent_pitches()[0] == pitch


def test_director_rotates_genres_after_first_episode(tmp_path):
    memory = DirectorMemory(tmp_path / "director.sqlite3")
    director = DirectorCore(memory, OfflineConceptProvider())

    first = director.create_next_pitch()
    second = director.create_next_pitch()

    assert first.genre == "horror"
    assert second.genre == "mystery"


def test_pitch_rejects_unsupported_genre():
    with pytest.raises(ValueError, match="Unsupported genre"):
        EpisodePitch(
            title="Test",
            genre="western",
            logline="A logline",
            premise="A premise",
            characters=[CharacterBlueprint("A", "lead", "A red scarf")],
        )


def test_character_rejects_missing_visual_identity():
    with pytest.raises(ValueError, match="visual_identity"):
        CharacterBlueprint("A", "lead", " ")


def test_memory_rejects_zero_history_limit(tmp_path):
    memory = DirectorMemory(tmp_path / "director.sqlite3")
    with pytest.raises(ValueError, match="at least 1"):
        memory.recent_pitches(0)
