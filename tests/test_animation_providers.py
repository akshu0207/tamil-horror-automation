from pathlib import Path
import pytest
from modules.director.character_profiles import load_character_profile
from modules.video_engine.providers import AnimationProviderRegistry, AnimationRequest, KlingManualProvider

def make_request(tmp_path):
    return AnimationRequest(
        episode_id="provider-test", profile=load_character_profile("aathirai"),
        scenes=({"shot_id": "village-walk", "description": "Aathirai walks along an original quiet Tamil village street.", "motion_direction": "Slow tracking camera; natural walking motion."},),
        output_path=tmp_path / "kling" / "provider-test.json",
        reference_image="assets/characters/aathirai/reference-sheet.jpg", duration_seconds=5,
    )

def test_manual_kling_provider_exports_package_without_spending_credits(tmp_path):
    provider = KlingManualProvider()
    job = provider.submit(make_request(tmp_path))
    assert job.provider == "kling_manual"
    assert job.status == "awaiting_manual_generation"
    assert job.artifact_path == tmp_path / "kling" / "provider-test.json"
    assert job.artifact_path.is_file()
    assert job.metadata == {"shot_count": 1, "credits_spent": 0}
    assert provider.get_status(job.job_id) == job

def test_manual_kling_download_is_explicitly_unsupported(tmp_path):
    provider = KlingManualProvider()
    job = provider.submit(make_request(tmp_path))
    with pytest.raises(NotImplementedError, match="cannot download videos"):
        provider.download(job.job_id, tmp_path / "clip.mp4")

def test_registry_selects_manual_provider_and_rejects_unknown():
    registry = AnimationProviderRegistry.with_free_first_defaults()
    assert isinstance(registry.get("KLING_MANUAL"), KlingManualProvider)
    with pytest.raises(KeyError, match="not registered"):
        registry.get("kling_api")

def test_registry_rejects_duplicate_provider_ids():
    registry = AnimationProviderRegistry()
    registry.register(KlingManualProvider())
    with pytest.raises(ValueError, match="already registered"):
        registry.register(KlingManualProvider())

@pytest.mark.parametrize("overrides", [
    {"episode_id": ""}, {"scenes": ()}, {"duration_seconds": 8}, {"output_path": Path("")},
])
def test_animation_request_rejects_invalid_inputs(tmp_path, overrides):
    values = {
        "episode_id": "valid", "profile": load_character_profile("aathirai"),
        "scenes": ({"description": "A scene"},), "output_path": tmp_path / "package.json",
        "duration_seconds": 5,
    }
    values.update(overrides)
    with pytest.raises(ValueError):
        AnimationRequest(**values)
