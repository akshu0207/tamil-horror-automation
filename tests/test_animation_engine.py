from pathlib import Path

import pytest

from modules.director.animation_engine import CharacterAnimationEngine
from modules.director.asset_manager import AssetProductionManager


def test_creates_animated_svg_with_motion_and_expression(tmp_path):
    manager = AssetProductionManager(tmp_path / "assets.sqlite3")
    result = CharacterAnimationEngine(asset_manager=manager).create(
        asset_key="minni-wave",
        character_name="மின்னி",
        visual_identity="Indigo shawl, copper pendant, silver braid.",
        output_directory=tmp_path / "animation",
        expression="happy",
        motion="wave",
    )
    content = Path(result.path).read_text(encoding="utf-8")
    assert "<animateTransform" in content
    assert "indefinite" in content
    assert result.registered
    asset = manager.get("minni-wave")
    assert asset["asset_type"] == "character_animation"
    assert asset["rights"]["rights_basis"] == "original"


def test_supports_only_declared_expression_and_motion_types(tmp_path):
    engine = CharacterAnimationEngine()
    with pytest.raises(ValueError, match="Unsupported expression"):
        engine.create(
            asset_key="x", character_name="M", visual_identity="Original",
            output_directory=tmp_path, expression="celebrity",
        )
    with pytest.raises(ValueError, match="Unsupported motion"):
        engine.create(
            asset_key="x", character_name="M", visual_identity="Original",
            output_directory=tmp_path, motion="dance",
        )


def test_rejects_blank_character_identity(tmp_path):
    with pytest.raises(ValueError, match="required"):
        CharacterAnimationEngine().create(
            asset_key="x", character_name=" ", visual_identity="Original",
            output_directory=tmp_path,
        )


def test_animation_file_is_deterministic_for_same_inputs(tmp_path):
    engine = CharacterAnimationEngine()
    first = engine.create(
        asset_key="same", character_name="Minni", visual_identity="Silver braid",
        output_directory=tmp_path / "one", expression="afraid", motion="surprised",
    )
    second = engine.create(
        asset_key="same", character_name="Minni", visual_identity="Silver braid",
        output_directory=tmp_path / "two", expression="afraid", motion="surprised",
    )
    assert Path(first.path).read_text(encoding="utf-8") == Path(second.path).read_text(encoding="utf-8")
