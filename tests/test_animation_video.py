from pathlib import Path
import subprocess

import pytest

from modules.director.animation_engine import AnimationFrameSequence
from modules.video_engine.animation_video import AnimationVideoRenderer


class FakeRasterizer:
    def __init__(self):
        self.calls = []

    def rasterize(self, svg_path, png_path, *, width, height):
        self.calls.append((svg_path, width, height))
        png_path.write_bytes(b"fake-png")


def make_sequence(tmp_path, count=3):
    paths = []
    for index in range(count):
        path = tmp_path / f"frame_{index:04d}.svg"
        path.write_text("<svg/>", encoding="utf-8")
        paths.append(str(path))
    return AnimationFrameSequence("hero", paths, 12, count / 12)


def test_rasterizes_all_frames_and_builds_mp4(tmp_path, monkeypatch):
    rasterizer = FakeRasterizer()
    commands = []

    def fake_run(command, **kwargs):
        commands.append(command)
        Path(command[-1]).write_bytes(b"fake-mp4")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr("modules.video_engine.animation_video.shutil.which", lambda _: "ffmpeg")
    monkeypatch.setattr("modules.video_engine.animation_video.subprocess.run", fake_run)
    output = AnimationVideoRenderer(rasterizer, ffmpeg="ffmpeg").render(
        make_sequence(tmp_path), tmp_path / "clip.mp4", width=320, height=400
    )
    assert output.read_bytes() == b"fake-mp4"
    assert len(rasterizer.calls) == 3
    assert rasterizer.calls[0][1:] == (320, 400)
    command = commands[0]
    assert command[command.index("-framerate") + 1] == "12"
    assert command[command.index("-i") + 1].endswith("frame_%04d.png")
    assert "-an" in command


def test_rejects_missing_svg_frames(tmp_path, monkeypatch):
    sequence = make_sequence(tmp_path)
    Path(sequence.frame_paths[1]).unlink()
    monkeypatch.setattr("modules.video_engine.animation_video.shutil.which", lambda _: "ffmpeg")
    with pytest.raises(FileNotFoundError, match="frames are missing"):
        AnimationVideoRenderer(FakeRasterizer()).render(sequence, tmp_path / "clip.mp4")


def test_rejects_empty_sequence(tmp_path, monkeypatch):
    monkeypatch.setattr("modules.video_engine.animation_video.shutil.which", lambda _: "ffmpeg")
    sequence = AnimationFrameSequence("empty", [], 12, 0)
    with pytest.raises(ValueError, match="cannot be empty"):
        AnimationVideoRenderer(FakeRasterizer()).render(sequence, tmp_path / "clip.mp4")


def test_reports_missing_optional_cairosvg(tmp_path, monkeypatch):
    from modules.video_engine.animation_video import CairoSVGFrameRasterizer
    import builtins

    original_import = builtins.__import__

    def blocked(name, *args, **kwargs):
        if name == "cairosvg":
            raise ImportError("not installed")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", blocked)
    with pytest.raises(RuntimeError, match="optional CairoSVG"):
        CairoSVGFrameRasterizer().rasterize(
            tmp_path / "x.svg", tmp_path / "x.png", width=100, height=100
        )


def test_build_command_rejects_invalid_fps(tmp_path):
    with pytest.raises(ValueError, match="FPS"):
        AnimationVideoRenderer.build_command(
            frame_pattern=tmp_path / "frame_%04d.png",
            fps=0,
            output_path=tmp_path / "clip.mp4",
        )


def test_transparent_frames_can_be_composited_over_environment(tmp_path, monkeypatch):
    from modules.video_engine.animation_video import CharacterSceneCompositor

    rasterizer = FakeRasterizer()
    commands = []

    def fake_run(command, **kwargs):
        commands.append(command)
        Path(command[-1]).write_bytes(b"composited-mp4")
        return subprocess.CompletedProcess(command, 0, "", "")

    background = tmp_path / "environment.png"
    background.write_bytes(b"background")
    monkeypatch.setattr("modules.video_engine.animation_video.shutil.which", lambda _: "ffmpeg")
    monkeypatch.setattr("modules.video_engine.animation_video.subprocess.run", fake_run)
    result = CharacterSceneCompositor(rasterizer).render_over_background(
        make_sequence(tmp_path),
        background,
        tmp_path / "scene.mp4",
        x=250,
        y=700,
    )
    assert result.read_bytes() == b"composited-mp4"
    command = commands[0]
    graph = command[command.index("-filter_complex") + 1]
    assert "overlay=x=250:y=700:shortest=1" in graph
    assert "-an" in command
    assert len(rasterizer.calls) == 3


def test_composite_command_rejects_invalid_dimensions(tmp_path):
    from modules.video_engine.animation_video import CharacterSceneCompositor

    with pytest.raises(ValueError, match="dimensions must be positive"):
        CharacterSceneCompositor.build_composite_command(
            background_path=tmp_path / "bg.png",
            frame_pattern=tmp_path / "frame_%04d.png",
            fps=12,
            output_path=tmp_path / "out.mp4",
            character_width=0,
        )


def test_composite_rejects_missing_background(tmp_path, monkeypatch):
    from modules.video_engine.animation_video import CharacterSceneCompositor

    monkeypatch.setattr("modules.video_engine.animation_video.shutil.which", lambda _: "ffmpeg")
    with pytest.raises(FileNotFoundError, match="Background image not found"):
        CharacterSceneCompositor(FakeRasterizer()).render_over_background(
            make_sequence(tmp_path), tmp_path / "missing.png", tmp_path / "out.mp4"
        )


def test_default_rasterizer_renders_procedural_character_with_pillow(tmp_path):
    from PIL import Image
    from modules.director.animation_engine import CharacterAnimationEngine
    from modules.video_engine.animation_video import PillowCharacterFrameRasterizer

    sequence = CharacterAnimationEngine().create_frames(
        asset_key="minni-test",
        character_name="மின்னி",
        visual_identity="Indigo shawl, copper pendant, silver braid.",
        output_directory=tmp_path / "svg",
        frame_count=4,
        fps=4,
        expression="afraid",
        motion="surprised",
        transparent_background=True,
    )
    target = tmp_path / "png" / "frame.png"
    PillowCharacterFrameRasterizer().rasterize(
        Path(sequence.frame_paths[0]), target, width=320, height=400
    )
    assert target.is_file()
    with Image.open(target) as rendered:
        assert rendered.size == (320, 400)
        assert rendered.mode == "RGBA"
        assert rendered.getbbox() is not None


def test_animation_renderer_uses_pillow_by_default():
    from modules.video_engine.animation_video import PillowCharacterFrameRasterizer

    assert isinstance(AnimationVideoRenderer().rasterizer, PillowCharacterFrameRasterizer)

