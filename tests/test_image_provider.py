from pathlib import Path

import pytest

from modules.director.image_provider import (
    ImageGenerationRequest,
    ImageGenerationResult,
    ImageProviderRegistry,
)


def make_request(**overrides):
    values = {
        "asset_id": "character-minni-master",
        "prompt": "Cinematic 3D anime character portrait",
        "negative_prompt": "text, watermark, distorted face",
        "output_path": Path("output/assets/character-references/minni/master.png"),
    }
    values.update(overrides)
    return ImageGenerationRequest(**values)


def test_request_accepts_reference_images_and_metadata():
    request = make_request(
        reference_images=(Path("assets/characters/aathirai/approved-master-reference.png"),),
        metadata={"character_id": "minni", "purpose": "master_reference"},
    )
    assert request.aspect_ratio == "9:16"
    assert request.reference_images[0].name == "approved-master-reference.png"
    assert request.metadata["character_id"] == "minni"


@pytest.mark.parametrize(
    "overrides",
    [
        {"asset_id": ""},
        {"prompt": " "},
        {"negative_prompt": ""},
        {"aspect_ratio": "3:2"},
        {"output_path": Path(".")},
        {"reference_images": (Path(""),)},
    ],
)
def test_request_rejects_invalid_inputs(overrides):
    with pytest.raises(ValueError):
        make_request(**overrides)


def test_result_is_successful_only_for_completed_output():
    completed = ImageGenerationResult(
        provider="comfyui_local",
        status="completed",
        output_path=Path("generated.png"),
    )
    pending = ImageGenerationResult(provider="comfyui_local", status="queued")
    assert completed.success
    assert not pending.success


def test_registry_requires_explicit_unique_provider_registration():
    class StubProvider:
        provider_id = "local_stub"

        def generate(self, request):
            return ImageGenerationResult(provider=self.provider_id, status="queued")

    registry = ImageProviderRegistry()
    provider = StubProvider()
    registry.register(provider)
    assert registry.get("local_stub") is provider
    assert registry.provider_ids == ("local_stub",)
    with pytest.raises(ValueError, match="already registered"):
        registry.register(provider)
    with pytest.raises(KeyError, match="Unknown image provider"):
        registry.get("hosted_paid")
