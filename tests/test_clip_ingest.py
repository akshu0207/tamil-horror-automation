import json
from pathlib import Path

import pytest

from modules.production_manager.clip_ingest import import_kling_clips, import_video_clips


def package_file(tmp_path):
    path = tmp_path / "kling-package.json"
    path.write_text(json.dumps({
        "episode_id": "episode-001",
        "shots": [
            {"shot_id": "scene-001-shot-001", "duration_seconds": 5, "prompt": "one"},
            {"shot_id": "scene-001-shot-002", "duration_seconds": 5, "prompt": "two"},
        ],
    }), encoding="utf-8")
    return path


def test_imports_clips_by_exact_shot_id_and_writes_manifest(tmp_path):
    package = package_file(tmp_path)
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "scene-001-shot-001.mp4").write_bytes(b"clip-one")
    (inbox / "scene-001-shot-002__final.mov").write_bytes(b"clip-two")

    result = import_kling_clips(
        package, inbox, tmp_path / "clips", tmp_path / "out" / "manifest.json"
    )

    assert result["ready_for_assembly"] is True
    assert len(result["clips"]) == 2
    assert (tmp_path / "clips" / "scene-001-shot-001.mp4").read_bytes() == b"clip-one"
    assert (tmp_path / "clips" / "scene-001-shot-002.mov").read_bytes() == b"clip-two"
    assert json.loads((tmp_path / "out" / "manifest.json").read_text())["episode_id"] == "episode-001"


def test_import_reports_missing_shots_without_guessing(tmp_path):
    package = package_file(tmp_path)
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "random-download.mp4").write_bytes(b"unknown")

    result = import_kling_clips(package, inbox, tmp_path / "clips", tmp_path / "manifest.json")

    assert result["ready_for_assembly"] is False
    assert result["missing_shot_ids"] == ["scene-001-shot-001", "scene-001-shot-002"]
    assert result["unmatched_files"] == [str(inbox / "random-download.mp4")]
    assert result["clips"] == []


def test_import_reports_ambiguous_files_instead_of_picking_one(tmp_path):
    package = package_file(tmp_path)
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "scene-001-shot-001.mp4").write_bytes(b"one")
    (inbox / "scene-001-shot-001__retry.mp4").write_bytes(b"two")
    (inbox / "scene-001-shot-002.mp4").write_bytes(b"three")

    result = import_kling_clips(package, inbox, tmp_path / "clips", tmp_path / "manifest.json")

    assert result["ready_for_assembly"] is False
    assert "scene-001-shot-001" in result["ambiguous_shots"]
    assert len(result["clips"]) == 1


def test_import_rejects_unsafe_or_duplicate_shot_ids(tmp_path):
    package = package_file(tmp_path)
    payload = json.loads(package.read_text())
    payload["shots"][0]["shot_id"] = "../outside"
    package.write_text(json.dumps(payload), encoding="utf-8")
    inbox = tmp_path / "inbox"
    inbox.mkdir()

    with pytest.raises(ValueError, match="Unsafe"):
        import_kling_clips(package, inbox, tmp_path / "clips", tmp_path / "manifest.json")


def test_import_requires_existing_inbox(tmp_path):
    with pytest.raises(FileNotFoundError, match="inbox does not exist"):
        import_kling_clips(package_file(tmp_path), tmp_path / "missing")



def test_google_flow_clip_import_records_provider_and_matches_shot_id(tmp_path):
    package = package_file(tmp_path)
    inbox = tmp_path / "flow-inbox"
    inbox.mkdir()
    (inbox / "scene-001-shot-001.mp4").write_bytes(b"flow-clip")
    result = import_video_clips(
        package, inbox, tmp_path / "clips", tmp_path / "flow-manifest.json",
        provider="google_flow",
    )
    assert result["provider"] == "google_flow_import"
    assert result["clips"][0]["shot_id"] == "scene-001-shot-001"
    assert result["ready_for_assembly"] is False
    assert result["missing_shot_ids"] == ["scene-001-shot-002"]
