from pathlib import Path

import pytest

from modules.video_engine.character_pipeline import (
    AnimeCharacterSpec,
    CharacterAssetManifest,
    CharacterAssetValidator,
    write_character_manifest,
)


def make_spec():
    return AnimeCharacterSpec(
        character_id="minni",
        display_name="Minni",
        silhouette="slender youthful silhouette",
        face_design="large expressive eyes and defined anime facial planes",
        hair_design="layered dark braid with shaped clumps",
        costume_design="indigo village outfit with woven details",
        palette=("#26345f", "#8b543d", "#c47a45"),
        forbidden_references=("existing anime characters", "recognisable studio designs"),
    )


def make_manifest(path):
    return CharacterAssetManifest(
        character_id="minni",
        blend_file=str(path),
        mesh_roles=("body", "face", "hair", "clothing"),
        armature_name="Minni_Rig",
        facial_controls=("blink", "eye_look", "brow", "mouth_open", "mouth_smile"),
        actions=("idle", "walk", "turn", "talk", "reaction"),
        material_slots=("skin", "hair", "cloth", "eye"),
        texture_memory_mb=256,
        polygon_budget=30000,
        provenance={
            "source": "original authored asset",
            "creator": "AI Director asset workflow",
            "license": "project-owned original work",
            "originality_review": "passed",
        },
    )


def test_valid_character_asset_passes_structural_validation(tmp_path):
    blend = tmp_path / "minni.blend"
    blend.write_bytes(b"blend")
    report = CharacterAssetValidator().validate(
        make_spec(), make_manifest(blend), base_directory=tmp_path
    )
    assert report.ready
    assert not report.errors
    assert report.warnings


def test_missing_anatomy_and_actions_are_blocked(tmp_path):
    blend = tmp_path / "minni.blend"
    blend.write_bytes(b"blend")
    manifest = make_manifest(blend)
    broken = CharacterAssetManifest(
        **{
            **manifest.__dict__,
            "mesh_roles": ("body",),
            "actions": ("idle",),
        }
    )
    report = CharacterAssetValidator().validate(
        make_spec(), broken, base_directory=tmp_path
    )
    assert not report.ready
    assert any("Missing mesh roles" in item for item in report.errors)
    assert any("Missing animation actions" in item for item in report.errors)


def test_character_id_mismatch_is_blocked(tmp_path):
    blend = tmp_path / "minni.blend"
    blend.write_bytes(b"blend")
    report = CharacterAssetValidator().validate(
        make_spec(),
        CharacterAssetManifest(**{**make_manifest(blend).__dict__, "character_id": "other"}),
        base_directory=tmp_path,
    )
    assert not report.ready
    assert any("IDs do not match" in item for item in report.errors)


def test_missing_provenance_is_blocked(tmp_path):
    blend = tmp_path / "minni.blend"
    blend.write_bytes(b"blend")
    manifest = CharacterAssetManifest(
        **{**make_manifest(blend).__dict__, "provenance": {}}
    )
    report = CharacterAssetValidator().validate(
        make_spec(), manifest, base_directory=tmp_path
    )
    assert not report.ready
    assert any("provenance fields" in item for item in report.errors)


def test_resource_budgets_are_enforced(tmp_path):
    blend = tmp_path / "minni.blend"
    blend.write_bytes(b"blend")
    manifest = CharacterAssetManifest(
        **{
            **make_manifest(blend).__dict__,
            "texture_memory_mb": 700,
            "polygon_budget": 50000,
        }
    )
    report = CharacterAssetValidator().validate(
        make_spec(), manifest, base_directory=tmp_path
    )
    assert not report.ready
    assert any("Texture memory budget exceeded" in item for item in report.errors)
    assert any("Polygon budget exceeded" in item for item in report.errors)


def test_manifest_writer_creates_json(tmp_path):
    blend = tmp_path / "minni.blend"
    blend.write_bytes(b"blend")
    destination = tmp_path / "assets" / "minni.json"
    written = write_character_manifest(make_manifest(blend), destination)
    assert written.is_file()
    assert '"character_id": "minni"' in written.read_text(encoding="utf-8")


def test_spec_rejects_empty_palette():
    with pytest.raises(ValueError, match="palette"):
        AnimeCharacterSpec(
            character_id="x", display_name="X", palette=()
        )
