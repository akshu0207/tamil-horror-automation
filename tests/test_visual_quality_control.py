from PIL import Image

from modules.director.visual_quality_control import (
    inspect_directory,
    inspect_visual_assets,
)


def make_image(path, *, size=(720, 1280), color=(100, 100, 100)):
    Image.new("RGB", size, color).save(path)


def test_empty_input_is_reported_without_claiming_success():
    report = inspect_visual_assets([])
    assert report.status == "no_images_to_check"
    assert report.checked_count == 0
    assert report.semantic_identity_status == "not_assessed"


def test_flags_wrong_aspect_ratio_and_low_resolution(tmp_path):
    image = tmp_path / "landscape.jpg"
    make_image(image, size=(640, 480))
    report = inspect_visual_assets([image])
    assert report.status == "review_required"
    assert "unexpected_aspect_ratio" in report.findings[0].issues
    assert "below_minimum_resolution" in report.findings[0].issues


def test_reports_corrupt_image(tmp_path):
    image = tmp_path / "broken.png"
    image.write_bytes(b"not an image")
    report = inspect_visual_assets([image])
    assert report.findings[0].status == "flagged"
    assert "unreadable_or_corrupt_image" in report.findings[0].issues


def test_reports_near_duplicate_frames(tmp_path):
    first = tmp_path / "first.png"
    second = tmp_path / "second.png"
    make_image(first)
    make_image(second)
    report = inspect_visual_assets([first, second])
    assert report.findings[1].duplicate_of == str(first)
    assert "near_duplicate_frame" in report.findings[1].issues


def test_directory_inspection_excludes_reference_inputs(tmp_path):
    make_image(tmp_path / "render.png")
    reference = tmp_path / "character-references" / "reference.png"
    reference.parent.mkdir()
    make_image(reference)
    report = inspect_directory(tmp_path)
    assert report.checked_count == 1
    assert report.findings[0].path.endswith("render.png")


def test_invalid_aspect_ratio_is_rejected(tmp_path):
    import pytest
    with pytest.raises(ValueError, match="Aspect ratio"):
        inspect_visual_assets([], expected_aspect_ratio=0)
