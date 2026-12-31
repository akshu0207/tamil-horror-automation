from dataclasses import replace

import pytest

from modules.director.core import DirectorCore, OfflineConceptProvider
from modules.director.direction_engine import SceneDirectionEngine
from modules.director.memory import DirectorMemory
from modules.director.production_blueprint_engine import ProductionBlueprintEngine
from modules.director.screenplay_engine import OfflineScreenplayProvider, ScreenplayEngine


def make_artifacts(tmp_path):
    episode = DirectorCore(
        DirectorMemory(tmp_path / "director.sqlite3"), OfflineConceptProvider()
    ).create_next_pitch()
    screenplay = ScreenplayEngine(OfflineScreenplayProvider()).create(episode)
    direction = SceneDirectionEngine().create(episode, screenplay)
    return episode, screenplay, direction


def test_blueprint_traces_episode_screenplay_and_direction(tmp_path):
    episode, screenplay, direction = make_artifacts(tmp_path)
    blueprint = ProductionBlueprintEngine().create(episode, screenplay, direction)
    assert blueprint.episode_id == episode.episode_id
    assert blueprint.screenplay_id == screenplay.screenplay_id
    assert blueprint.direction_plan_id == direction.plan_id
    assert [scene.scene_number for scene in blueprint.scenes] == [scene.number for scene in screenplay.scenes]


def test_blueprint_maps_shots_dialogue_and_sound(tmp_path):
    episode, screenplay, direction = make_artifacts(tmp_path)
    blueprint = ProductionBlueprintEngine().create(episode, screenplay, direction)
    for production, script, directed in zip(blueprint.scenes, screenplay.scenes, direction.scenes):
        assert len(production.shots) == len(directed.shots)
        assert [cue.text for cue in production.dialogue] == [line.text for line in script.dialogue]
        assert production.sound_cues == directed.sound_design


def test_blueprint_declares_environment_and_character_visual_assets(tmp_path):
    episode, screenplay, direction = make_artifacts(tmp_path)
    blueprint = ProductionBlueprintEngine().create(episode, screenplay, direction)
    kinds = {asset.asset_type for asset in blueprint.asset_requirements}
    assert "environment_visual" in kinds
    assert "character_visual" in kinds
    assert all(asset.rights_status == "pending" for asset in blueprint.asset_requirements)
    assert len(blueprint.pending_asset_keys) == len(blueprint.asset_requirements)


def test_blueprint_deduplicates_reused_character_visuals(tmp_path):
    episode, screenplay, direction = make_artifacts(tmp_path)
    blueprint = ProductionBlueprintEngine().create(episode, screenplay, direction)
    character_assets = [
        asset.asset_key for asset in blueprint.asset_requirements
        if asset.asset_type == "character_visual"
    ]
    assert len(character_assets) == len(set(character_assets))


def test_engine_rejects_direction_for_different_screenplay(tmp_path):
    episode, screenplay, direction = make_artifacts(tmp_path)
    bad_direction = replace(direction, screenplay_id="not-this-screenplay")
    with pytest.raises(ValueError, match="invalid direction plan"):
        ProductionBlueprintEngine().create(episode, screenplay, bad_direction)


def test_engine_rejects_screenplay_for_different_episode(tmp_path):
    episode, screenplay, direction = make_artifacts(tmp_path)
    other = DirectorCore(
        DirectorMemory(tmp_path / "other.sqlite3"), OfflineConceptProvider()
    ).create_next_pitch()
    with pytest.raises(ValueError, match="different episode"):
        ProductionBlueprintEngine().create(other, screenplay, direction)


def test_blueprint_serializes_without_losing_nested_data(tmp_path):
    episode, screenplay, direction = make_artifacts(tmp_path)
    data = ProductionBlueprintEngine().create(episode, screenplay, direction).to_dict()
    assert data["scenes"][0]["shots"][0]["visual_asset_keys"]
    assert data["asset_requirements"][0]["rights_status"] == "pending"



def test_blueprint_declares_voice_and_sound_assets(tmp_path):
    episode, screenplay, direction = make_artifacts(tmp_path)
    blueprint = ProductionBlueprintEngine().create(episode, screenplay, direction)
    kinds = {asset.asset_type for asset in blueprint.asset_requirements}
    if any(scene.dialogue for scene in screenplay.scenes):
        assert "dialogue_voice" in kinds
    if any(scene.sound_design for scene in direction.scenes):
        assert "sound_effect" in kinds
