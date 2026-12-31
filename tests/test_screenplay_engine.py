import pytest

from modules.director.continuity import CanonicalCharacter, ContinuityStore, ContinuityEvent, WorldProfile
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
    assert len(screenplay.scenes) == 5
    assert screenplay.next_week_teaser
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
        def generate_screenplay(self, episode, *, continuity_context=""):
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


def test_engine_passes_approved_world_context_to_provider(tmp_path):
    pitch = make_pitch(tmp_path)
    store = ContinuityStore(tmp_path / "director.sqlite3")
    world = WorldProfile(name="மழை நகரம்", premise="மழை நினைவுகளை மாற்றும் நகரம்",
                         rules=["நினைவுகள் எழுத்தாகத் தோன்றும்"])
    store.create_world(world)
    lead = pitch.characters[0]
    store.register_character(CanonicalCharacter(
        character_id="lead-1", world_id=world.world_id, name=lead.name,
        role=lead.role, appearance=lead.visual_identity,
        personality=lead.personality, voice_identity=lead.voice_notes,
        backstory=lead.backstory,
    ))
    store.record_event(ContinuityEvent(
        world_id=world.world_id, event_type="discovery",
        summary="முக்கிய கதாபாத்திரம் பழைய நினைவைக் கண்டுபிடித்தார்.",
        episode_id="previous-episode", character_ids=["lead-1"], canonical=True,
    ))

    class CapturingProvider:
        received_context = ""

        def generate_screenplay(self, episode, *, continuity_context=""):
            self.received_context = continuity_context
            return OfflineScreenplayProvider().generate_screenplay(episode)

    provider = CapturingProvider()
    ScreenplayEngine(provider, continuity_store=store).create(pitch, world_id=world.world_id)

    assert "WORLD: மழை நகரம்" in provider.received_context
    assert lead.name in provider.received_context
    assert "முக்கிய கதாபாத்திரம் பழைய நினைவைக் கண்டுபிடித்தார்." in provider.received_context


def test_engine_requires_store_when_world_id_is_given(tmp_path):
    pitch = make_pitch(tmp_path)
    with pytest.raises(ValueError, match="ContinuityStore is required"):
        ScreenplayEngine(OfflineScreenplayProvider()).create(pitch, world_id="missing-store")


def test_engine_without_world_keeps_empty_continuity_context(tmp_path):
    pitch = make_pitch(tmp_path)

    class CapturingProvider:
        received_context = None

        def generate_screenplay(self, episode, *, continuity_context=""):
            self.received_context = continuity_context
            return OfflineScreenplayProvider().generate_screenplay(episode)

    provider = CapturingProvider()
    ScreenplayEngine(provider).create(pitch)
    assert provider.received_context == ""


def test_engine_automatically_retries_screenplay_with_fewer_than_five_scenes(tmp_path):
    pitch = make_pitch(tmp_path)
    offline = OfflineScreenplayProvider()
    full = offline.generate_screenplay(pitch)
    from modules.director.screenplay import Screenplay
    short = Screenplay(
        episode_id=full.episode_id, title=full.title, genre=full.genre,
        language=full.language, hook=full.hook, scenes=full.scenes[:4],
        ending=full.ending, next_week_teaser=full.next_week_teaser,
    )

    class RetryingProvider:
        calls = 0
        contexts = []

        def generate_screenplay(self, episode, *, continuity_context=""):
            self.calls += 1
            self.contexts.append(continuity_context)
            return short if self.calls == 1 else offline.generate_screenplay(episode)

    provider = RetryingProvider()
    result = ScreenplayEngine(provider).create(pitch)
    assert provider.calls == 2
    assert len(result.scenes) == 5
    assert "AUTOMATIC REWRITE REQUIRED" in provider.contexts[1]
