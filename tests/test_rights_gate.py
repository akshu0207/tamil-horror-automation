from pathlib import Path

import pytest

from modules.director.rights_gate import (
    validate_asset_record,
    validate_production_assets,
)


def test_original_asset_requires_creator_and_creation_method():
    record = {
        "path": "scene.png",
        "media_type": "image",
        "rights_basis": "original",
        "creator": "Project team",
        "creation_method": "Generated from an original text prompt",
    }
    result = validate_asset_record(record)
    assert result["rights_basis"] == "original"
    assert result["creation_method"] == "Generated from an original text prompt"


def test_licensed_asset_requires_license_evidence():
    record = {
        "path": "music.wav",
        "media_type": "audio",
        "rights_basis": "licensed",
        "creator": "Composer",
        "license_name": "Example commercial licence",
    }
    with pytest.raises(ValueError, match="license_url or evidence_ref"):
        validate_asset_record(record)


def test_public_domain_asset_requires_basis_and_jurisdiction():
    record = {
        "path": "archive.png",
        "media_type": "image",
        "rights_basis": "public_domain",
        "creator": "Unknown",
        "public_domain_basis": "Documented term expired",
        "jurisdiction": "India",
    }
    assert validate_asset_record(record)["jurisdiction"] == "India"


def test_unknown_or_unverified_rights_are_rejected():
    record = {
        "path": "download.png",
        "media_type": "image",
        "rights_basis": "unknown",
        "creator": "Unknown",
    }
    with pytest.raises(ValueError, match="unsupported rights_basis"):
        validate_asset_record(record)


def test_production_blocks_when_required_asset_has_no_record(tmp_path):
    image = tmp_path / "scene.png"
    image.touch()
    with pytest.raises(ValueError, match="rights metadata missing"):
        validate_production_assets([], [image], base=tmp_path)


def test_production_accepts_complete_records_for_all_required_assets(tmp_path):
    image = tmp_path / "scene.png"
    audio = tmp_path / "mix.wav"
    image.touch()
    audio.touch()
    records = [
        {
            "path": "scene.png",
            "media_type": "image",
            "rights_basis": "original",
            "creator": "Project team",
            "creation_method": "Created for this production",
        },
        {
            "path": "mix.wav",
            "media_type": "audio",
            "rights_basis": "licensed",
            "creator": "Composer",
            "license_name": "Commercial audio licence",
            "license_url": "https://example.org/licence",
        },
    ]
    result = validate_production_assets(records, [image, audio], base=tmp_path)
    assert [item["rights_basis"] for item in result] == ["original", "licensed"]


def test_duplicate_asset_records_are_rejected(tmp_path):
    image = tmp_path / "scene.png"
    image.touch()
    record = {
        "path": "scene.png",
        "media_type": "image",
        "rights_basis": "original",
        "creator": "Project team",
        "creation_method": "Created for this production",
    }
    with pytest.raises(ValueError, match="Duplicate asset rights entry"):
        validate_production_assets([record, record], [image], base=tmp_path)



def test_reusable_source_policy_expands_to_each_asset(tmp_path):
    from modules.director.rights_gate import expand_source_policies

    clip = tmp_path / "clip.mp4"
    voice = tmp_path / "voice.mp3"
    clip.touch()
    voice.touch()
    assets = [
        {"path": str(clip), "media_type": "video", "source_id": "kling_manual"},
        {"path": str(voice), "media_type": "audio", "source_id": "edge_tts"},
    ]
    policy = {
        key: {
            "reviewed_for_monetized_youtube": True,
            "rights_basis": "licensed",
            "creator": "Provider",
            "license_name": "Reviewed provider terms",
            "license_url": "https://example.org/terms",
        }
        for key in ("kling_manual", "edge_tts")
    }
    records = expand_source_policies(assets, policy)
    assert [record["path"] for record in records] == [str(clip), str(voice)]
    assert all(record["rights_basis"] == "licensed" for record in records)


def test_reusable_source_policy_fails_closed_until_reviewed():
    from modules.director.rights_gate import expand_source_policies

    with pytest.raises(ValueError, match="not been reviewed"):
        expand_source_policies(
            [{"path": "clip.mp4", "media_type": "video", "source_id": "kling_manual"}],
            {"kling_manual": {"reviewed_for_monetized_youtube": False}},
        )
