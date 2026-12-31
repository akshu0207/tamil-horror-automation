from pathlib import Path

from modules.director.asset_manager import AssetProductionManager
from modules.director.models import CharacterBlueprint, EpisodePitch
from modules.director.production_blueprint import AssetRequirement, ProductionBlueprint, ProductionScene, ProductionShot
from modules.director.visual_asset_engine import VisualAssetEngine


def sample_episode():
    character = CharacterBlueprint(
        name="மின்னி", role="கதை சொல்லி",
        visual_identity="A small copper pendant, indigo shawl, and a distinctive silver braid.",
        character_id="character-minni",
    )
    return EpisodePitch(
        title="நிலவின் கீழ் வீடு", genre="mystery",
        logline="A forgotten house answers a question.",
        premise="An original mystery in a quiet coastal village.",
        characters=[character], episode_id="episode-visual-test",
    )


def sample_blueprint(episode):
    return ProductionBlueprint(
        episode_id=episode.episode_id, screenplay_id="screenplay-1",
        direction_plan_id="direction-1",
        scenes=[ProductionScene(1, [ProductionShot(1, 4, "wide", "wide", "slow pan", [
            "scene-001-environment", "character-character-minni-visual"
        ])], [], [], "Dissolve")],
        asset_requirements=[
            AssetRequirement("scene-001-environment", "environment_visual", "A moonlit coastal village."),
            AssetRequirement(
                "character-character-minni-visual", "character_visual",
                "Character portrait", character_id="character-minni",
            ),
            AssetRequirement("scene-001-dialogue-001", "dialogue_voice", "Voice line"),
        ],
    )


def test_produces_original_svg_environment_and_character_assets(tmp_path):
    episode = sample_episode()
    manager = AssetProductionManager(tmp_path / "assets.sqlite3")
    report = VisualAssetEngine(asset_manager=manager).produce(
        episode, sample_blueprint(episode), output_directory=tmp_path / "visuals",
    )
    assert report.success
    assert set(report.generated) == {
        "scene-001-environment", "character-character-minni-visual"
    }
    for key in report.generated:
        asset = manager.get(key)
        assert asset["status"] == "placeholder"
        assert asset["rights"]["rights_basis"] == "original"
        assert Path(asset["path"]).read_text(encoding="utf-8").startswith("<svg")
    brief = __import__("json").loads((tmp_path / "visuals" / "visual-production-brief.json").read_text(encoding="utf-8"))
    character_brief = next(item for item in brief["assets"] if item["asset_type"] == "character_visual")
    assert character_brief["status"] == "blocked_missing_reference"
    assert character_brief["reference_images"] == []
    assert "canonical reference image is missing" in character_brief["reference_note"].lower()
    assert character_brief["aspect_ratio"] == "9:16"
    assert not brief["provider_calls_made"]


def test_visual_generation_does_not_claim_voice_assets_are_ready(tmp_path):
    episode = sample_episode()
    manager = AssetProductionManager(tmp_path / "assets.sqlite3")
    blueprint = sample_blueprint(episode)
    VisualAssetEngine(asset_manager=manager).produce(
        episode, blueprint, output_directory=tmp_path / "visuals",
    )
    audit = manager.audit(blueprint, base=tmp_path)
    assert not audit["ready"]
    assert audit["missing"] == ["scene-001-dialogue-001"]
    assert audit["not_approved"] == ["scene-001-environment", "character-character-minni-visual"]


def test_rejects_blueprint_for_another_episode(tmp_path):
    episode = sample_episode()
    blueprint = sample_blueprint(episode)
    other = EpisodePitch(
        title="வேறு", genre="drama", logline="Different.",
        premise="Another story.", characters=episode.characters,
        episode_id="other-episode",
    )
    try:
        VisualAssetEngine().produce(
            other, blueprint, output_directory=tmp_path / "visuals",
        )
    except ValueError as exc:
        assert "different episode" in str(exc)
    else:
        raise AssertionError("Expected episode mismatch to fail")



def test_aathirai_visual_brief_uses_committed_canonical_reference(tmp_path):
    from modules.director.character_profiles import load_character_profile

    profile = load_character_profile("aathirai")
    episode = EpisodePitch(
        title="ஆதிரை", genre="horror", logline="ஒரு இரவு", premise="ஒரு மர்மம்",
        characters=[profile.to_blueprint()], episode_id="aathirai-reference-test",
    )
    blueprint = ProductionBlueprint(
        episode_id=episode.episode_id, screenplay_id="screenplay-a",
        direction_plan_id="direction-a",
        scenes=[ProductionScene(1, [ProductionShot(1, 5, "medium", "vertical", "slow push", [
            "aathirai-portrait"
        ])], [], [], "Cut")],
        asset_requirements=[AssetRequirement(
            "aathirai-portrait", "character_visual", "Canonical Aathirai portrait",
            character_id="aathirai",
        )],
    )
    VisualAssetEngine().produce(episode, blueprint, output_directory=tmp_path / "visuals")
    import json
    brief = json.loads((tmp_path / "visuals" / "visual-production-brief.json").read_text(encoding="utf-8"))
    character = brief["assets"][0]
    assert character["status"] == "prompt_ready"
    assert character["reference_images"] == ["assets/characters/aathirai/reference-sheet.jpg"]
    assert "22-year-old Tamil young woman" in character["prompt"]
