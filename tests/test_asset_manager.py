from pathlib import Path

import pytest

from modules.director.asset_manager import AssetProductionManager
from modules.director.production_blueprint import AssetRequirement, ProductionBlueprint


def blueprint(*keys):
    return ProductionBlueprint(
        episode_id="episode-1", screenplay_id="screenplay-1",
        direction_plan_id="direction-1", scenes=[
            __import__("modules.director.production_blueprint", fromlist=["ProductionScene"]).ProductionScene(
                1, [
                    __import__("modules.director.production_blueprint", fromlist=["ProductionShot"]).ProductionShot(
                        1, 3.0, "wide", "wide", "static", [keys[0]]
                    )
                ], [], [], "Cut"
            )
        ],
        asset_requirements=[AssetRequirement(key, "environment_visual", "Original scene background") for key in keys],
    )


def rights(path):
    return {
        "path": str(path), "rights_basis": "original",
        "creator": "Project team", "media_type": "image",
        "creation_method": "Created specifically for this fictional production",
    }


def test_register_and_get_asset(tmp_path):
    file = tmp_path / "scene.png"
    file.write_bytes(b"image-placeholder")
    manager = AssetProductionManager(tmp_path / "assets.sqlite3")
    manager.register("scene-1", "environment_visual", file, rights(file))
    result = manager.get("scene-1")
    assert result["status"] == "available"
    assert result["rights"]["rights_basis"] == "original"


def test_register_rejects_missing_file(tmp_path):
    manager = AssetProductionManager(tmp_path / "assets.sqlite3")
    missing = tmp_path / "missing.png"
    with pytest.raises(FileNotFoundError):
        manager.register("scene-1", "environment_visual", missing, rights(missing))


def test_register_rejects_path_mismatch(tmp_path):
    file = tmp_path / "scene.png"
    file.write_bytes(b"image-placeholder")
    manager = AssetProductionManager(tmp_path / "assets.sqlite3")
    with pytest.raises(ValueError, match="path must match"):
        manager.register("scene-1", "environment_visual", file, rights(tmp_path / "other.png"))


def test_audit_reports_missing_blueprint_assets(tmp_path):
    manager = AssetProductionManager(tmp_path / "assets.sqlite3")
    report = manager.audit(blueprint("scene-1", "scene-2"), base=tmp_path)
    assert not report["ready"]
    assert report["missing"] == ["scene-1", "scene-2"]


def test_audit_passes_when_all_assets_are_registered(tmp_path):
    file1, file2 = tmp_path / "one.png", tmp_path / "two.png"
    file1.write_bytes(b"one")
    file2.write_bytes(b"two")
    manager = AssetProductionManager(tmp_path / "assets.sqlite3")
    manager.register("scene-1", "environment_visual", file1, rights(file1))
    manager.register("scene-2", "environment_visual", file2, rights(file2))
    report = manager.audit(blueprint("scene-1", "scene-2"), base=tmp_path)
    assert report["ready"]
    assert report["ready_count"] == 2


def test_rejected_asset_blocks_readiness(tmp_path):
    file = tmp_path / "scene.png"
    file.write_bytes(b"image")
    manager = AssetProductionManager(tmp_path / "assets.sqlite3")
    manager.register("scene-1", "environment_visual", file, rights(file))
    manager.reject("scene-1", "Licence evidence was not acceptable.")
    report = manager.audit(blueprint("scene-1"), base=tmp_path)
    assert not report["ready"]
    assert report["rejected"] == ["scene-1"]


def test_reusable_assets_are_listed_by_type(tmp_path):
    file = tmp_path / "character.png"
    file.write_bytes(b"image")
    manager = AssetProductionManager(tmp_path / "assets.sqlite3")
    manager.register("char-1", "character_visual", file, rights(file))
    assert [item["asset_key"] for item in manager.find_reusable("character_visual")] == ["char-1"]


def test_unknown_rejection_raises_key_error(tmp_path):
    manager = AssetProductionManager(tmp_path / "assets.sqlite3")
    with pytest.raises(KeyError):
        manager.reject("unknown", "Rejected")



def test_audit_rejects_registered_asset_with_wrong_type(tmp_path):
    file = tmp_path / "scene.png"
    file.write_bytes(b"image")
    manager = AssetProductionManager(tmp_path / "assets.sqlite3")
    manager.register("scene-1", "character_visual", file, rights(file))
    report = manager.audit(blueprint("scene-1"), base=tmp_path)
    assert not report["ready"]
    assert report["invalid_rights"] == ["scene-1"]



def test_placeholder_assets_do_not_pass_production_audit(tmp_path):
    file = tmp_path / "scene.svg"
    file.write_text("<svg/>", encoding="utf-8")
    manager = AssetProductionManager(tmp_path / "assets.sqlite3")
    manager.register("scene-1", "environment_visual", file, rights(file), status="placeholder")
    report = manager.audit(blueprint("scene-1"), base=tmp_path)
    assert not report["ready"]
    assert report["not_approved"] == ["scene-1"]
    assert manager.find_reusable("environment_visual") == []


def test_placeholder_requires_review_before_approval(tmp_path):
    file = tmp_path / "scene.svg"
    file.write_text("<svg/>", encoding="utf-8")
    manager = AssetProductionManager(tmp_path / "assets.sqlite3")
    manager.register("scene-1", "environment_visual", file, rights(file), status="placeholder")
    with pytest.raises(KeyError):
        manager.approve("scene-1", reviewer="director")
    file.write_text("final reviewed artwork", encoding="utf-8")
    manager.register("scene-1", "environment_visual", file, rights(file), status="pending_review")
    manager.approve("scene-1", reviewer="human reviewer", notes="Approved final art.")
    assert manager.get("scene-1")["status"] == "available"
    assert manager.audit(blueprint("scene-1"), base=tmp_path)["ready"]
