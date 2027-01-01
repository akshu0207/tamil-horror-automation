import json
from pathlib import Path

from modules.director.image_generation_pipeline import VisualImageGenerationPipeline
from modules.director.image_provider import (
    ImageGenerationResult,
    ImageProviderRegistry,
)


PNG = b"\x89PNG\r\n\x1a\n" + b"fake-png-payload"


class FakeImageProvider:
    provider_id = "fake-image"

    def __init__(self, *, wrong_path=False, invalid_png=False, raise_error=False):
        self.requests = []
        self.wrong_path = wrong_path
        self.invalid_png = invalid_png
        self.raise_error = raise_error

    def generate(self, request):
        self.requests.append(request)
        if self.raise_error:
            raise RuntimeError("simulated provider outage")
        target = request.output_path.with_name("wrong.png") if self.wrong_path else request.output_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"not-an-image" if self.invalid_png else PNG)
        return ImageGenerationResult(
            provider=self.provider_id,
            status="completed",
            output_path=target,
            message="mock generation",
        )


def make_brief(path, *, reference=""):
    assets = [{
        "asset_key": "scene-001-environment",
        "asset_type": "environment_visual",
        "status": "prompt_ready",
        "prompt": "A cinematic Tamil village street at night.",
        "negative_prompt": "text, watermark",
        "aspect_ratio": "9:16",
        "reference_images": [],
    }, {
        "asset_key": "character-aathirai-visual",
        "asset_type": "character_visual",
        "character_id": "aathirai",
        "status": "prompt_ready",
        "prompt": "Preserve the canonical Aathirai identity.",
        "negative_prompt": "identity drift, text",
        "aspect_ratio": "9:16",
        "reference_images": [reference] if reference else [],
    }]
    path.write_text(json.dumps({
        "episode_id": "episode-image-test",
        "assets": assets,
    }, ensure_ascii=False), encoding="utf-8")


def test_executes_visual_brief_and_writes_machine_readable_manifest(tmp_path):
    brief = tmp_path / "visual-production-brief.json"
    make_brief(brief)
    provider = FakeImageProvider()
    registry = ImageProviderRegistry()
    registry.register(provider)

    report = VisualImageGenerationPipeline(
        registry, "fake-image", project_root=tmp_path,
    ).run(brief)

    assert report.success
    assert len(report.completed) == 2
    assert not report.failed
    assert len(provider.requests) == 2
    assert all(request.aspect_ratio == "9:16" for request in provider.requests)
    assert all(Path(item.output_path).read_bytes().startswith(PNG) for item in report.completed)
    manifest = json.loads(Path(report.manifest_path).read_text(encoding="utf-8"))
    assert manifest["episode_id"] == "episode-image-test"
    assert manifest["human_review_required"] is False
    assert "licence determination" in manifest["rights_note"]


def test_passes_existing_character_reference_to_provider(tmp_path):
    reference = tmp_path / "aathirai-master.png"
    reference.write_bytes(PNG)
    brief = tmp_path / "visual-production-brief.json"
    make_brief(brief, reference="aathirai-master.png")
    provider = FakeImageProvider()
    registry = ImageProviderRegistry()
    registry.register(provider)

    report = VisualImageGenerationPipeline(
        registry, "fake-image", project_root=tmp_path,
    ).run(brief)

    assert report.success
    character_request = next(
        request for request in provider.requests
        if request.asset_id == "character-aathirai-visual"
    )
    assert character_request.reference_images == (reference.resolve(),)


def test_rejects_provider_output_outside_requested_path(tmp_path):
    brief = tmp_path / "visual-production-brief.json"
    make_brief(brief)
    provider = FakeImageProvider(wrong_path=True)
    registry = ImageProviderRegistry()
    registry.register(provider)

    report = VisualImageGenerationPipeline(
        registry, "fake-image", project_root=tmp_path,
    ).run(brief)

    assert not report.success
    assert len(report.failed) == 2
    assert all("did not match" in item.message for item in report.failed)


def test_rejects_non_png_provider_output(tmp_path):
    brief = tmp_path / "visual-production-brief.json"
    make_brief(brief)
    provider = FakeImageProvider(invalid_png=True)
    registry = ImageProviderRegistry()
    registry.register(provider)

    report = VisualImageGenerationPipeline(
        registry, "fake-image", project_root=tmp_path,
    ).run(brief)

    assert not report.success
    assert len(report.failed) == 2
    assert all("not a valid PNG" in item.message for item in report.failed)


def test_missing_reference_fails_only_that_job_without_provider_call(tmp_path):
    brief = tmp_path / "visual-production-brief.json"
    make_brief(brief, reference="missing-reference.png")
    provider = FakeImageProvider()
    registry = ImageProviderRegistry()
    registry.register(provider)

    report = VisualImageGenerationPipeline(
        registry, "fake-image", project_root=tmp_path,
    ).run(brief)

    assert not report.success
    assert len(provider.requests) == 1
    assert any("does not exist" in item.message for item in report.failed)



def test_duplicate_asset_keys_are_rejected_without_overwriting_first_output(tmp_path):
    brief = tmp_path / "visual-production-brief.json"
    make_brief(brief)
    data = json.loads(brief.read_text(encoding="utf-8"))
    data["assets"].append(dict(data["assets"][0]))
    brief.write_text(json.dumps(data), encoding="utf-8")
    provider = FakeImageProvider()
    registry = ImageProviderRegistry()
    registry.register(provider)

    report = VisualImageGenerationPipeline(
        registry, "fake-image", project_root=tmp_path,
    ).run(brief)

    assert len(provider.requests) == 2
    assert len(report.completed) == 2
    assert len(report.failed) == 1
    assert "Duplicate asset_key" in report.failed[0].message


def test_provider_exception_is_recorded_and_remaining_jobs_continue(tmp_path):
    brief = tmp_path / "visual-production-brief.json"
    make_brief(brief)
    provider = FakeImageProvider(raise_error=True)
    registry = ImageProviderRegistry()
    registry.register(provider)

    report = VisualImageGenerationPipeline(
        registry, "fake-image", project_root=tmp_path,
    ).run(brief)

    assert len(provider.requests) == 2
    assert len(report.failed) == 2
    assert all("simulated provider outage" in item.message for item in report.failed)
    manifest = json.loads(Path(report.manifest_path).read_text(encoding="utf-8"))
    assert len(manifest["failed"]) == 2


def test_new_character_image_is_persisted_as_reusable_master_reference(tmp_path):
    brief = tmp_path / "visual-production-brief.json"
    make_brief(brief)
    data = json.loads(brief.read_text(encoding="utf-8"))
    character = data["assets"][1]
    character["reference_generation_required"] = True
    character["reference_generation_job"] = {
        "output_path": "output/assets/character-references/new-character/master-reference.png",
    }
    brief.write_text(json.dumps(data), encoding="utf-8")
    provider = FakeImageProvider()
    registry = ImageProviderRegistry()
    registry.register(provider)

    report = VisualImageGenerationPipeline(
        registry, "fake-image", project_root=tmp_path,
    ).run(brief)

    assert report.success
    completed = next(
        item for item in report.completed
        if item.asset_id == "character-aathirai-visual"
    )
    reference = tmp_path / "output/assets/character-references/new-character/master-reference.png"
    assert completed.canonical_reference_path == str(reference.resolve())
    assert reference.read_bytes() == PNG
    manifest = json.loads(Path(report.manifest_path).read_text(encoding="utf-8"))
    manifest_character = next(
        item for item in manifest["completed"]
        if item["asset_id"] == "character-aathirai-visual"
    )
    assert manifest_character["canonical_reference_path"] == str(reference.resolve())


def test_character_reference_output_cannot_escape_project_root(tmp_path):
    brief = tmp_path / "visual-production-brief.json"
    make_brief(brief)
    data = json.loads(brief.read_text(encoding="utf-8"))
    character = data["assets"][1]
    character["reference_generation_required"] = True
    character["reference_generation_job"] = {"output_path": "../outside/master.png"}
    brief.write_text(json.dumps(data), encoding="utf-8")
    provider = FakeImageProvider()
    registry = ImageProviderRegistry()
    registry.register(provider)

    report = VisualImageGenerationPipeline(
        registry, "fake-image", project_root=tmp_path,
    ).run(brief)

    assert not report.success
    failure = next(
        item for item in report.failed
        if item.asset_id == "character-aathirai-visual"
    )
    assert "escapes the project root" in failure.message
