import pytest

from modules.director.core import DirectorCore, OfflineConceptProvider
from modules.director.memory import DirectorMemory
from modules.director.screenplay import DialogueLine, Screenplay, ScreenplayScene
from modules.director.screenplay_engine import OfflineScreenplayProvider, ScreenplayEngine


def make_pitch(tmp_path):
    memory = DirectorMemory(tmp_path / "director.sqlite3")
    return DirectorCore(memory, OfflineConceptProvider()).create_next_pitch()


def test_offline_provider_expands_pitch_into_structured_scenes(tmp_path):
    pitch = make_pitch(tmp_path)
    screenplay = ScreenplayEngine(OfflineScreenplayProvider()).create(pitch)

    assert screenplay.episode_id == pitch.episode_id
    assert screenplay.title == pitch.title
    assert len(screenplay.scenes) >= 3
    assert screenplay.scenes[0].dialogue
    assert all(scene.camera_direction and scene.sound_cues for scene in screenplay.scenes)


def test_screenplay_round_trip_preserves_nested_dialogue(tmp_path):
    screenplay = Screenplay(
        episode_id="ep-1", title="Test", genre="drama", language="ta",
        hook="ஒரு கேள்வி.", ending="பதில் கிடைக்கிறது.",
        scenes=[ScreenplayScene(
            number=1, heading="உள். வீடு - இரவு", visual_action="அவள் கதவைத் திறக்கிறாள்.",
            emotional_beat="பயம்", camera_direction="மெதுவான நெருக்கக் காட்சி",
            dialogue=[DialogueLine("அனு", "யார் அங்கே?")]
        )]
    )
    restored = Screenplay.from_dict(screenplay.to_dict())
    assert restored == screenplay


def test_engine_rejects_screenplay_for_another_episode(tmp_path):
    pitch = make_pitch(tmp_path)

    class WrongEpisodeProvider:
        def generate_screenplay(self, episode):
            return Screenplay(
                episode_id="wrong", title=episode.title, genre=episode.genre,
                language=episode.language, hook="Hook", ending="End",
                scenes=[ScreenplayScene(1, "INT", "Action", "Beat", "Camera")]
            )

    with pytest.raises(ValueError, match="different episode"):
        ScreenplayEngine(WrongEpisodeProvider()).create(pitch)


def test_scene_rejects_empty_camera_direction():
    with pytest.raises(ValueError, match="camera_direction"):
        ScreenplayScene(1, "INT", "Action", "Beat", " ")
