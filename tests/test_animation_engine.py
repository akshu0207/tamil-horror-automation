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


def test_exports_static_svg_frame_sequence(tmp_path):
    engine = CharacterAnimationEngine()
    sequence = engine.create_frames(
        asset_key="minni-wave",
        character_name="மின்னி",
        visual_identity="Indigo shawl, copper pendant, silver braid.",
        output_directory=tmp_path / "frames",
        frame_count=8,
        fps=8,
        expression="happy",
        motion="wave",
    )
    assert len(sequence.frame_paths) == 8
    assert sequence.fps == 8
    assert sequence.duration_seconds == 1
    frames = [Path(item).read_text(encoding="utf-8") for item in sequence.frame_paths]
    assert all("<animateTransform" not in frame for frame in frames)
    assert all('transform="' in frame for frame in frames)
    assert len(set(frames)) > 2


def test_frame_sequence_rejects_unreasonable_settings(tmp_path):
    engine = CharacterAnimationEngine()
    with pytest.raises(ValueError, match="Frame count"):
        engine.create_frames(
            asset_key="x", character_name="M", visual_identity="Original",
            output_directory=tmp_path, frame_count=1,
        )
    with pytest.raises(ValueError, match="FPS"):
        engine.create_frames(
            asset_key="x", character_name="M", visual_identity="Original",
            output_directory=tmp_path, fps=0,
        )


def test_exports_transparent_character_frames_when_requested(tmp_path):
    sequence = CharacterAnimationEngine().create_frames(
        asset_key="transparent-minni",
        character_name="மின்னி",
        visual_identity="Indigo shawl and copper pendant.",
        output_directory=tmp_path / "transparent",
        frame_count=4,
        transparent_background=True,
    )
    svg = Path(sequence.frame_paths[0]).read_text(encoding="utf-8")
    assert '<rect width="640" height="800"' not in svg
    assert '<circle cx="320" cy="275"' not in svg
    assert '<ellipse cx="320" cy="330"' in svg
