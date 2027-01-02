import json
from datetime import date
from pathlib import Path

from modules.production_manager.complete_episode import complete_episode
from modules.production_manager.store import ProductionStore


def make_inputs(tmp_path):
    episode_id = "episode-finalize-001"
    screenplay = {
        "episode_id": episode_id, "title": "இரவு வீடு", "genre": "horror",
        "language": "ta", "hook": "அந்த வீட்டில் யாரோ காத்திருந்தார்கள்.",
        "ending": "ஐந்தாவது கதவுக்குப் பின்னால் யாரோ அவளை அழைத்தார்கள்.",
        "next_week_teaser": "அடுத்த வாரம்: அந்தக் குரலின் ரகசியம் வெளிவரும்.",
        "scenes": [
            {
                "number": n, "heading": f"உள். வீடு - காட்சி {n}",
                "visual_action": f"ஆதிரை தடயம் {n}ஐ பார்க்கிறாள்.",
                "emotional_beat": f"பயம் {n} அதிகரிக்கிறது.",
                "camera_direction": "மெதுவான நெருக்கக் காட்சி.",
                "sound_cues": ["மெல்லிய காற்றின் சத்தம்"],
                "dialogue": [{"character": "ஆதிரை", "text": f"என்ன இது {n}?", "delivery": "கிசுகிசுப்பாக"}],
            } for n in range(1, 6)
        ],
    }
    artifact = tmp_path / "production.json"
    artifact.write_text(json.dumps({
        "run": {
            "episode": {
                "episode_id": episode_id, "title": "இரவு வீடு",
                "logline": "ஒரு பழைய வீட்டின் ரகசியம்.",
                "characters": [{"name": "ஆதிரை"}],
            },
            "screenplay": screenplay,
        }
    }, ensure_ascii=False), encoding="utf-8")
    package = tmp_path / "flow-package.json"
    package.write_text(json.dumps({
        "episode_id": episode_id,
        "shots": [
            {"shot_id": f"scene-{n:03d}-shot-001", "duration_seconds": 5}
            for n in range(1, 6)
        ],
    }), encoding="utf-8")
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    for n in range(1, 6):
        (inbox / f"scene-{n:03d}-shot-001.mp4").write_bytes(f"clip-{n}".encode())
    return artifact, package, inbox, episode_id


def install_fake_voice(monkeypatch, tmp_path, episode_id):
    import modules.production_manager.complete_episode as pipeline
    audio_root = tmp_path / "output" / "audio" / episode_id
    audio_root.mkdir(parents=True)
    master = audio_root / "master.mp3"
    subtitles = audio_root / "master.srt"
    master.write_bytes(b"master-audio")
    subtitles.write_text("1\n00:00:00,000 --> 00:00:01,000\nவணக்கம்\n", encoding="utf-8")
    scene_audio = []
    segments = []
    for n in range(1, 6):
        path = audio_root / f"scene-{n}.mp3"
        path.write_bytes(f"voice-{n}".encode())
        scene_audio.append({
            "scene_number": n, "audio_path": str(path.resolve()),
            "start": float(n - 1), "end": float(n),
        })
        segments.append({
            "scene_number": n, "start": float(n - 1),
            "end": float(n) - 0.1, "text": f"வரி {n}", "speaker": "ஆதிரை",
        })
    manifest = audio_root / f"{episode_id}-voice-manifest.json"
    manifest.write_text(json.dumps({
        "episode_id": episode_id, "audio_path": str(master.resolve()),
        "subtitle_path": str(subtitles.resolve()), "scene_audio": scene_audio,
        "segments": segments,
    }, ensure_ascii=False), encoding="utf-8")

    def fake_voice(*args, **kwargs):
        return {
            "audio_path": master, "subtitle_path": subtitles,
            "manifest_path": manifest,
        }

    monkeypatch.setattr(pipeline, "generate_screenplay_audio_sync", fake_voice)


def test_finalizer_waits_for_truthful_rights_metadata_then_requests_final_review(tmp_path, monkeypatch):
    import modules.production_manager.complete_episode as pipeline

    artifact, package, inbox, episode_id = make_inputs(tmp_path)
    install_fake_voice(monkeypatch, tmp_path, episode_id)
    output = tmp_path / "output"
    rights_file = tmp_path / "rights.json"

    first = complete_episode(
        artifact, package, flow_inbox=inbox, rights_file=rights_file,
        week_start=date(2027, 1, 4), database=tmp_path / "production.db",
        output_directory=output,
    )
    assert first["status"] == "awaiting_source_policy"
    template = json.loads(Path(first["rights_template"]).read_text(encoding="utf-8"))
    assert set(template["sources"]) == {"google_flow", "edge_tts"}
    for source_id, record in template["sources"].items():
        record.update({
            "reviewed_for_monetized_youtube": True,
            "rights_basis": "licensed",
            "creator": "Test fixture provider",
            "license_name": "Test fixture terms",
            "license_url": "https://example.org/test-terms",
        })
    rights_file.write_text(json.dumps(template), encoding="utf-8")

    rendered_paths = {}
    def fake_render(*args, **kwargs):
        shorts = []
        for n in range(1, 6):
            path = tmp_path / f"short-{n}.mp4"
            path.write_bytes(b"finished-short")
            rendered_paths[f"short-{n}"] = path
            shorts.append({
                "content_key": f"{episode_id}-short-{n:02d}", "video_path": str(path),
                "qc": {"passed": True, "width": 1080, "height": 1920},
            })
        compilation_path = tmp_path / "weekend-full.mp4"
        compilation_path.write_bytes(b"finished-compilation")
        rendered_paths["weekend-full"] = compilation_path
        return {
            "all_technical_qc_passed": True,
            "shorts": shorts,
            "compilation": {
                "content_key": f"{episode_id}-weekend-compilation", "video_path": str(compilation_path),
                "qc": {"passed": True, "width": 1920, "height": 1080},
            },
            "report_path": "render-report.json",
        }
    monkeypatch.setattr(pipeline, "render_weekly_release", fake_render)
    result = complete_episode(
        artifact, package, flow_inbox=inbox, rights_file=rights_file,
        week_start=date(2027, 1, 4), database=tmp_path / "production.db",
        output_directory=output,
    )

    assert result["status"] == "awaiting_final_video_review"
    assert result["audio"]["reused"] is True
    assert len(result["pending_youtube_approval_targets"]) == 6
    assert len(result["creator_studio_review_ids"]) == 6
    from modules.production_manager.creator_studio import CreatorStudioStore
    reviews = CreatorStudioStore(tmp_path / "production.db").list_reviews()
    assert len(reviews) == 6
    assert all(item["status"] == "pending" and item["video_available"] for item in reviews)
    checklist = reviews[0]["ai_checks"]["youtube_policy_checklist"]
    assert checklist["status"] == "review_required"
    assert checklist["checks"]["ai_disclosure"] == "pending"
    assert checklist["checks"]["made_for_kids"] is None
    assert {item["content_key"] for item in reviews} == {f"{episode_id}-short-{n:02d}" for n in range(1, 6)} | {f"{episode_id}-weekend-compilation"}
    store = ProductionStore(tmp_path / "production.db")
    assert store.approval_status("youtube_upload", "episode-finalize-001-short-01") == "pending"
    assert store.approval_status("youtube_upload", "episode-finalize-001-weekend-compilation") == "pending"
    assert Path(result["report_path"]).is_file()
    assert "No video has been uploaded" in result["publishing_note"]


def test_finalizer_reports_missing_flow_shots_without_generating_voice(tmp_path, monkeypatch):
    import modules.production_manager.complete_episode as pipeline

    artifact, package, inbox, episode_id = make_inputs(tmp_path)
    (inbox / "scene-005-shot-001.mp4").unlink()
    monkeypatch.setattr(
        pipeline, "generate_screenplay_audio_sync",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("voice should not start")),
    )
    result = complete_episode(
        artifact, package, flow_inbox=inbox, rights_file=tmp_path / "rights.json",
        database=tmp_path / "production.db", output_directory=tmp_path / "output",
    )
    assert result["status"] == "waiting_for_flow_clips"
    assert result["missing_shot_ids"] == ["scene-005-shot-001"]
