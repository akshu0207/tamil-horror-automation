import json
from pathlib import Path

import pytest

from modules.production_manager.weekly_renderer import (
    group_clips_by_scene, render_weekly_release,
)


def test_group_clips_by_scene_preserves_source_order():
    clips = [
        {"shot_id": "scene-002-shot-001", "path": "two"},
        {"shot_id": "scene-001-shot-001", "path": "one"},
        {"shot_id": "scene-002-shot-002", "path": "three"},
    ]
    selected = group_clips_by_scene(clips, [1, 2])
    assert [item["path"] for item in selected] == ["two", "one", "three"]


def test_group_clips_by_scene_rejects_missing_scene():
    with pytest.raises(ValueError, match="No imported Kling clips"):
        group_clips_by_scene([{"shot_id": "scene-001-shot-001"}], [1, 2])


def test_weekly_renderer_creates_five_shorts_and_compilation(tmp_path, monkeypatch):
    import modules.production_manager.weekly_renderer as renderer

    output = tmp_path / "videos"
    clip_manifest = tmp_path / "clips.json"
    voice_manifest = tmp_path / "voice.json"
    video_plan = tmp_path / "plan.json"
    rights_file = tmp_path / "rights.json"
    audio = tmp_path / "full-audio.mp3"
    subtitles = tmp_path / "full.srt"
    audio.write_bytes(b"audio")
    subtitles.write_text("1\n00:00:00,000 --> 00:00:01,000\nவணக்கம்\n", encoding="utf-8")
    clips = []
    scene_audio = []
    segments = []
    for number in range(1, 6):
        clip_path = tmp_path / f"scene-{number:03d}-shot-001.mp4"
        clip_path.write_bytes(b"video")
        clips.append({
            "shot_id": f"scene-{number:03d}-shot-001",
            "path": str(clip_path), "duration_seconds": 5,
        })
        scene_voice = tmp_path / f"scene-{number:03d}.mp3"
        scene_voice.write_bytes(b"voice")
        scene_audio.append({
            "scene_number": number, "audio_path": str(scene_voice),
            "start": float(number - 1), "end": float(number),
        })
        segments.append({
            "scene_number": number, "start": float(number - 1),
            "end": float(number) - 0.1, "text": f"வரி {number}", "speaker": "",
        })
    clip_manifest.write_text(json.dumps({
        "episode_id": "episode-1", "ready_for_assembly": True,
        "clips": clips, "video": {"width": 1080, "height": 1920, "fps": 30},
    }), encoding="utf-8")
    voice_manifest.write_text(json.dumps({
        "audio_path": str(audio), "subtitle_path": str(subtitles),
        "scene_audio": scene_audio, "segments": segments,
    }), encoding="utf-8")
    video_plan.write_text(json.dumps({
        "short_video_plan": [
            {"content_key": f"short-{number}", "scene_numbers": [number]}
            for number in range(1, 6)
        ],
        "compilation_video_plan": {"content_key": "weekend-full"},
    }), encoding="utf-8")
    rights_file.write_text(json.dumps({"assets": []}), encoding="utf-8")

    def fake_render(manifest, audio_path, video_path, **kwargs):
        Path(video_path).parent.mkdir(parents=True, exist_ok=True)
        Path(video_path).write_bytes(b"rendered")
        return Path(video_path)

    monkeypatch.setattr(renderer, "render_kling_clips", fake_render)
    monkeypatch.setattr(renderer, "inspect_render", lambda path, **kwargs: {"passed": True, "path": str(path)})

    report = render_weekly_release(
        video_plan, clip_manifest, voice_manifest, rights_file, output
    )

    assert len(report["shorts"]) == 5
    assert report["compilation"]["content_key"] == "weekend-full"
    assert report["all_technical_qc_passed"] is True
    assert (output / "short-1.mp4").is_file()
    assert (output / "weekend-full.mp4").is_file()
    assert (output / "weekly-render-report.json").is_file()
