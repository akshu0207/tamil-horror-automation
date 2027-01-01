import base64
import io
import json

from PIL import Image

from modules.director.ollama_vision_inspector import OllamaVisionInspector


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps({"message": {"content": json.dumps(self.payload)}}).encode()


def make_image(path):
    Image.new("RGB", (720, 1280), (80, 90, 100)).save(path)


def test_local_vision_review_passes_only_explicit_positive_findings(tmp_path, monkeypatch):
    image = tmp_path / "frame.jpg"
    make_image(image)
    monkeypatch.setattr(
        "modules.director.ollama_vision_inspector.urlopen",
        lambda *args, **kwargs: FakeResponse({
            "identity_match": "yes", "single_braid_visible": "yes",
            "style_match": "yes", "confidence": 0.91, "issues": [],
            "explanation": "Face and single braid match.",
        }),
    )
    result = OllamaVisionInspector().inspect_image(
        image, expected_identity="Aathirai; one long black braid"
    )
    assert result.status == "passed"
    assert result.single_braid_visible == "yes"


def test_uncertain_findings_never_pass(tmp_path, monkeypatch):
    image = tmp_path / "frame.jpg"
    make_image(image)
    monkeypatch.setattr(
        "modules.director.ollama_vision_inspector.urlopen",
        lambda *args, **kwargs: FakeResponse({
            "identity_match": "uncertain", "single_braid_visible": "uncertain",
            "style_match": "yes", "confidence": 0.8, "issues": [],
            "explanation": "Hair is hidden.",
        }),
    )
    result = OllamaVisionInspector().inspect_image(image, expected_identity="Aathirai")
    assert result.status == "review_required"


def test_directory_report_excludes_reference_assets(tmp_path, monkeypatch):
    make_image(tmp_path / "frame.jpg")
    reference_dir = tmp_path / "character-references"
    reference_dir.mkdir()
    make_image(reference_dir / "master.jpg")
    monkeypatch.setattr(
        "modules.director.ollama_vision_inspector.urlopen",
        lambda *args, **kwargs: FakeResponse({
            "identity_match": "yes", "single_braid_visible": "yes",
            "style_match": "yes", "confidence": 0.9, "issues": [],
            "explanation": "Matches.",
        }),
    )
    report = OllamaVisionInspector().inspect_directory(
        tmp_path, expected_identity="Aathirai"
    )
    assert report.checked_count == 1
    assert report.flagged_count == 0


def test_invalid_model_schema_is_rejected(tmp_path, monkeypatch):
    image = tmp_path / "frame.jpg"
    make_image(image)
    monkeypatch.setattr(
        "modules.director.ollama_vision_inspector.urlopen",
        lambda *args, **kwargs: FakeResponse({"identity_match": "maybe"}),
    )
    import pytest
    with pytest.raises(RuntimeError, match="schema"):
        OllamaVisionInspector().inspect_image(image, expected_identity="Aathirai")
