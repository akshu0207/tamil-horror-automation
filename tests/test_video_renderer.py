import json
from pathlib import Path

import pytest

from modules.video_engine.video_renderer import (
    build_render_command,
    fit_scene_durations,
    load_manifest,
    render_video,
    build_clip_render_command,
    render_kling_clips,
)


def test_load_manifest_rejects_empty_scenes(tmp_path):
    manifest = tmp_path / "scenes.json"
    manifest.write_text(json.dumps({"scenes": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="at least one scene"):
        load_manifest(manifest)


def test_build_command_creates_vertical_concat_and_audio_map(tmp_path):
    image = tmp_path / "scene.png"
    audio = tmp_path / "mix.mp3"
    output = tmp_path / "final.mp4"
    scenes = [{"resolved_image": image, "duration": 5}]

    command = build_render_command(
        scenes=scenes,
        audio_path=audio,
        output_path=output,
    )

    graph = command[command.index("-filter_complex") + 1]
    assert "scale=1080:1920:force_original_aspect_ratio=increase" in graph
    assert "concat=n=1:v=1:a=0[video]" in graph
    assert command[command.index("-map") + 1] == "[video]"
    assert "1:a:0" in command
    assert str(output) == command[-1]


def test_render_rejects_missing_audio_before_ffmpeg(tmp_path, monkeypatch):
    image = tmp_path / "scene.png"
    image.write_bytes(b"not-a-real-image")
    manifest = tmp_path / "scenes.json"
    manifest.write_text(
        json.dumps({"scenes": [{"image": "scene.png", "duration": 3}]}),
        encoding="utf-8",
    )
    monkeypatch.setattr("modules.video_engine.video_renderer.shutil.which", lambda _: "ffmpeg")

    with pytest.raises(FileNotFoundError, match="Audio track not found"):
        render_video(manifest, tmp_path / "missing.mp3", tmp_path / "out.mp4")


def test_render_rejects_missing_scene_image(tmp_path, monkeypatch):
    audio = tmp_path / "audio.mp3"
    audio.write_bytes(b"audio")
    manifest = tmp_path / "scenes.json"
    manifest.write_text(
        json.dumps({"scenes": [{"image": "missing.png", "duration": 3}]}),
        encoding="utf-8",
    )
    monkeypatch.setattr("modules.video_engine.video_renderer.shutil.which", lambda _: "ffmpeg")

    with pytest.raises(FileNotFoundError, match="Scene 1 image not found"):
        render_video(manifest, audio, tmp_path / "out.mp4")


def test_build_command_adds_subtitle_filter(tmp_path):
    image = tmp_path / "scene.png"
    subtitle = tmp_path / "captions.srt"
    command = build_render_command(
        scenes=[{"resolved_image": image, "duration": 4}],
        audio_path=tmp_path / "audio.mp3",
        output_path=tmp_path / "out.mp4",
        subtitle_path=subtitle,
    )
    graph = command[command.index("-filter_complex") + 1]
    assert "subtitles=filename=" in graph
    assert "[captioned]" in graph
    assert "[captioned]" in command


def test_fit_scene_durations_extends_last_scene_to_cover_audio():
    scenes = [
        {"resolved_image": Path("one.png"), "duration": 3},
        {"resolved_image": Path("two.png"), "duration": 2},
    ]
    fitted = fit_scene_durations(scenes, 8)
    assert [scene["duration"] for scene in fitted] == [3, 5.0]
    assert scenes[1]["duration"] == 2  # input is not mutated


def test_fit_scene_durations_rejects_invalid_audio_duration():
    with pytest.raises(ValueError, match="Audio duration must be positive"):
        fit_scene_durations([{"duration": 1}], 0)



def test_render_blocks_assets_without_rights_metadata(tmp_path, monkeypatch):
    image = tmp_path / "scene.png"
    audio = tmp_path / "audio.mp3"
    image.write_bytes(b"image")
    audio.write_bytes(b"audio")
    manifest = tmp_path / "scenes.json"
    manifest.write_text(
        json.dumps({"scenes": [{"image": "scene.png", "duration": 3}]}),
        encoding="utf-8",
    )
    monkeypatch.setattr("modules.video_engine.video_renderer.shutil.which", lambda _: "ffmpeg")

    with pytest.raises(ValueError, match="rights metadata missing"):
        render_video(manifest, audio, tmp_path / "out.mp4")


def test_build_clip_command_normalizes_and_concatenates_video_inputs(tmp_path):
    clips = [
        {"resolved_path": tmp_path / "one.mp4", "duration": 5},
        {"resolved_path": tmp_path / "two.mp4", "duration": 5},
    ]
    command = build_clip_render_command(
        clips=clips, audio_path=tmp_path / "audio.mp3",
        output_path=tmp_path / "final.mp4", tail_pad_seconds=2,
    )
    graph = command[command.index("-filter_complex") + 1]
    assert "concat=n=2:v=1:a=0[video]" in graph
    assert "scale=1080:1920:force_original_aspect_ratio=increase" in graph
    assert "tpad=stop_mode=clone:stop_duration=2.000" in graph
    assert command[command.index("-map") + 1] == "[video]"
    assert "2:a:0" in command


def test_kling_clip_render_requires_rights_metadata_before_ffmpeg(tmp_path, monkeypatch):
    clip = tmp_path / "shot.mp4"
    audio = tmp_path / "audio.mp3"
    clip.write_bytes(b"video")
    audio.write_bytes(b"audio")
    manifest = tmp_path / "clips.json"
    manifest.write_text(json.dumps({
        "ready_for_assembly": True,
        "clips": [{"shot_id": "shot-1", "path": str(clip), "duration_seconds": 5}],
    }), encoding="utf-8")
    monkeypatch.setattr("modules.video_engine.video_renderer.shutil.which", lambda _: "ffmpeg")
    with pytest.raises(ValueError, match="rights metadata missing"):
        render_kling_clips(manifest, audio, tmp_path / "final.mp4")
