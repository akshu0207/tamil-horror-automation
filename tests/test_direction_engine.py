import pytest

from modules.director.core import DirectorCore, OfflineConceptProvider
from modules.director.direction_engine import (
    DirectionPlanValidator, OfflineDirectionProvider, SceneDirectionEngine,
)
from modules.director.memory import DirectorMemory
from modules.director.screenplay_engine import OfflineScreenplayProvider, ScreenplayEngine


def make_pair(tmp_path):
    episode = DirectorCore(
        DirectorMemory(tmp_path / "director.sqlite3"), OfflineConceptProvider()
    ).create_next_pitch()
    screenplay = ScreenplayEngine(OfflineScreenplayProvider()).create(episode)
    return episode, screenplay


def test_offline_direction_covers_each_screenplay_scene(tmp_path):
    episode, screenplay = make_pair(tmp_path)
    plan = SceneDirectionEngine().create(episode, screenplay)
    assert plan.episode_id == episode.episode_id
    assert plan.screenplay_id == screenplay.screenplay_id
    assert [scene.scene_number for scene in plan.scenes] == [scene.number for scene in screenplay.scenes]
    assert all(len(scene.shots) >= 1 for scene in plan.scenes)


def test_direction_includes_dialogue_performance_and_sound_cues(tmp_path):
    episode, screenplay = make_pair(tmp_path)
    plan = SceneDirectionEngine().create(episode, screenplay)
    first = plan.scenes[0]
    assert first.performances[0].character == episode.characters[0].name
    assert first.performances[0].vocal_delivery
    assert first.sound_design == screenplay.scenes[0].sound_cues


def test_engine_rejects_screenplay_for_another_episode(tmp_path):
    episode, screenplay = make_pair(tmp_path)
    other, _ = make_pair(tmp_path)
    with pytest.raises(ValueError, match="different episode"):
        SceneDirectionEngine().create(other, screenplay)


def test_validator_rejects_plan_for_wrong_screenplay(tmp_path):
    episode, screenplay = make_pair(tmp_path)
    plan = OfflineDirectionProvider().direct(episode, screenplay)
    from dataclasses import replace
    errors = DirectionPlanValidator().validate(
        episode, screenplay, replace(plan, screenplay_id="wrong")
    )
    assert any("different screenplay" in error for error in errors)


def test_engine_rejects_undeclared_performer(tmp_path):
    episode, screenplay = make_pair(tmp_path)
    from dataclasses import replace
    from modules.director.scene_direction import PerformanceCue
    plan = OfflineDirectionProvider().direct(episode, screenplay)
    first = replace(
        plan.scenes[0],
        performances=[PerformanceCue("Unknown", "left", "wave", "smile")],
    )
    bad = replace(plan, scenes=[first, *plan.scenes[1:]])
    class BadProvider:
        def direct(self, episode, screenplay):
            return bad
    with pytest.raises(ValueError, match="undeclared character"):
        SceneDirectionEngine(BadProvider()).create(episode, screenplay)


def test_direction_plan_serializes_to_dict(tmp_path):
    episode, screenplay = make_pair(tmp_path)
    data = SceneDirectionEngine().create(episode, screenplay).to_dict()
    assert data["episode_id"] == episode.episode_id
    assert data["scenes"][0]["shots"][0]["shot_type"] == "establishing"
