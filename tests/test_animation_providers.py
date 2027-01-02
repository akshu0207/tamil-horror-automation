from pathlib import Path

import pytest

from modules.director.character_profiles import load_character_profile
from modules.video_engine.jobs import AnimationJobStore
from modules.video_engine.providers import (
    AnimationProviderRegistry, AnimationRequest, GoogleFlowCLIProvider,
)


@pytest.fixture(autouse=True)
def mock_gflow_generation(monkeypatch):
    from types import SimpleNamespace
    import modules.video_engine.providers.google_flow_cli as flow_module

    def fake_run(argv, **kwargs):
        output = Path(argv[argv.index("--out-file") + 1])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"mock-mp4")
        return SimpleNamespace(returncode=0, stdout="{}", stderr="")

    monkeypatch.setattr(flow_module.subprocess, "run", fake_run)


def make_request(tmp_path, episode_id="provider-test", filename="provider-test.json"):
    return AnimationRequest(
        episode_id=episode_id,
        profile=load_character_profile("aathirai"),
        scenes=(
            {
                "shot_id": "village-walk",
                "description": "Aathirai walks along an original quiet Tamil village street.",
                "motion_direction": "Slow tracking camera; natural walking motion.",
            },
        ),
        output_path=tmp_path / "flow" / filename,
        reference_image="assets/characters/aathirai/reference-sheet.jpg",
        duration_seconds=5,
    )


def test_flow_package_export_and_persistence_without_spending_credits(tmp_path):
    database = tmp_path / "jobs.sqlite3"
    store = AnimationJobStore(database)
    provider = GoogleFlowCLIProvider(job_store=store, profile="flow-test")
    job = provider.submit(make_request(tmp_path))
    assert job.provider == "google_flow_cli"
    assert job.status == "completed"
    assert job.artifact_path == tmp_path / "flow" / "provider-test.json"
    assert job.artifact_path.is_file()
    assert job.metadata["reserved_credit_budget"] > 0
    assert AnimationJobStore(database).get_job(job.job_id).episode_id == "provider-test"


def test_flow_jobs_survive_provider_recreation(tmp_path):
    database = tmp_path / "jobs.sqlite3"
    first_provider = GoogleFlowCLIProvider(job_store=AnimationJobStore(database))
    created = first_provider.submit(make_request(tmp_path))

    restarted_provider = GoogleFlowCLIProvider(job_store=AnimationJobStore(database))
    assert restarted_provider.get_status(created.job_id) == created


def test_multiple_flow_exports_for_same_episode_get_unique_persistent_jobs(tmp_path):
    store = AnimationJobStore(tmp_path / "jobs.sqlite3")
    provider = GoogleFlowCLIProvider(job_store=store)
    first = provider.submit(make_request(tmp_path, filename="first.json"))
    second = provider.submit(make_request(tmp_path, filename="second.json"))

    assert first.job_id != second.job_id
    records = store.list_jobs(episode_id="provider-test")
    assert {record.job_id for record in records} == {first.job_id, second.job_id}


def test_flow_download_copies_generated_clip(tmp_path):
    provider = GoogleFlowCLIProvider(job_store=AnimationJobStore(tmp_path / "jobs.sqlite3"))
    job = provider.submit(make_request(tmp_path))
    destination = tmp_path / "clip.mp4"
    assert provider.download(job.job_id, destination) == destination
    assert destination.read_bytes() == b"mock-mp4"


def test_flow_provider_rejects_unknown_job(tmp_path):
    provider = GoogleFlowCLIProvider(job_store=AnimationJobStore(tmp_path / "jobs.sqlite3"))
    with pytest.raises(KeyError, match="Unknown animation job"):
        provider.get_status("missing-job")


def test_registry_exposes_google_flow_only_and_rejects_unknown():
    registry = AnimationProviderRegistry.with_free_first_defaults()
    with pytest.raises(KeyError, match="not registered"):
        registry.get("unknown_provider")


def test_registry_rejects_duplicate_provider_ids():
    registry = AnimationProviderRegistry()
    registry.register(GoogleFlowCLIProvider(job_store=AnimationJobStore(":memory:")))
    with pytest.raises(ValueError, match="already registered"):
        registry.register(GoogleFlowCLIProvider(job_store=AnimationJobStore(":memory:")))


@pytest.mark.parametrize(
    "overrides",
    [
        {"episode_id": ""},
        {"scenes": ()},
        {"duration_seconds": 8},
        {"output_path": Path("")},
    ],
)
def test_animation_request_rejects_invalid_inputs(tmp_path, overrides):
    values = {
        "episode_id": "valid",
        "profile": load_character_profile("aathirai"),
        "scenes": ({"description": "A scene"},),
        "output_path": tmp_path / "package.json",
        "duration_seconds": 5,
    }
    values.update(overrides)
    with pytest.raises(ValueError):
        AnimationRequest(**values)


def test_flow_provider_passes_all_character_profiles_to_package(tmp_path):
    import json
    from modules.director.character_profiles import CharacterProfile
    from modules.director.models import CharacterBlueprint

    lead = load_character_profile("aathirai")
    supporting = CharacterProfile.from_blueprint(CharacterBlueprint(
        name="மாலா", role="supporting",
        visual_identity="A 29-year-old Tamil woman with a braid and green cotton saree.",
        character_id="mala-provider-test",
    ))
    request = AnimationRequest(
        episode_id="multi-cast-provider", profile=lead,
        scenes=({
            "shot_id": "scene-001-shot-001",
            "description": "ஆதிரை and மாலா stand in a dim hallway.",
            "motion_direction": "Slow camera push-in.",
            "character_id": lead.character_id,
            "character_ids": [lead.character_id, supporting.character_id],
        },),
        output_path=tmp_path / "multi-cast.json",
        character_profiles={supporting.character_id: supporting},
    )
    provider = GoogleFlowCLIProvider(job_store=AnimationJobStore(tmp_path / "jobs.sqlite3"))
    job = provider.submit(request)
    package = json.loads(job.artifact_path.read_text(encoding="utf-8"))
    assert package["shots"][0]["character_ids"] == ["aathirai", "mala-provider-test"]
    assert "mala-provider-test" in package["character_references"]



def test_google_flow_provider_executes_guarded_commands_and_collects_clips(tmp_path):
    import json

    store = AnimationJobStore(tmp_path / "flow-jobs.sqlite3")
    provider = GoogleFlowCLIProvider(
        job_store=store, profile="flow-test", max_credits_per_clip=12
    )
    request = make_request(tmp_path, filename="flow-package.json")
    job = provider.submit(request)

    assert job.provider == "google_flow_cli"
    assert job.status == "completed"
    assert job.metadata["reserved_credit_budget"] == 12
    assert job.metadata["max_credits_per_clip"] == 12
    package = json.loads(job.artifact_path.read_text(encoding="utf-8"))
    assert package["provider"] == "google_flow_cli"
    assert "Google Flow" in package["suggested_settings"]["note"]
    assert package["provider"] == "google_flow_cli"
    assert package["suggested_settings"]["aspect_ratio"] == "9:16"
    assert "Google Flow" in package["suggested_settings"]["note"]
    assert len(package["commands"]) == 1
    command = package["commands"][0]
    argv = command["argv"]
    assert argv[0:3] == ["gflow", "video", "i2v"]
    assert "--max-credits" in argv
    assert argv[argv.index("--max-credits") + 1] == "12"
    assert "--profile" in argv
    assert argv[argv.index("--profile") + 1] == "flow-test"
    assert "--duration" not in argv
    assert "--out-file" in argv
    assert "ON-SCREEN TEXT EXCLUSION" in argv[5]
    assert "Do not create visible words" in argv[5]
    assert command["output_file"].endswith("village-walk.mp4")
    assert "unofficial" in package["usage_note"].lower()
    assert provider.get_status(job.job_id) == job


def test_google_flow_rejects_aathirai_benchmark_video_as_generation_reference(tmp_path):
    request = make_request(tmp_path)
    request = AnimationRequest(
        episode_id=request.episode_id,
        profile=request.profile,
        scenes=request.scenes,
        output_path=tmp_path / "flow" / "benchmark-rejected.json",
        reference_image="assets/characters/aathirai/visual-benchmark-first-flow.mp4",
        duration_seconds=request.duration_seconds,
    )
    provider = GoogleFlowCLIProvider(
        job_store=AnimationJobStore(tmp_path / "jobs.sqlite3"), profile="flow-test"
    )
    with pytest.raises(ValueError, match="benchmark video as a start frame"):
        provider.submit(request)


def test_google_flow_provider_rejects_zero_credit_cap():
    with pytest.raises(ValueError, match="at least 1"):
        GoogleFlowCLIProvider(max_credits_per_clip=0)


def test_google_flow_download_is_implemented(tmp_path):
    provider = GoogleFlowCLIProvider(job_store=AnimationJobStore(tmp_path / "flow-jobs.sqlite3"))
    job = provider.submit(make_request(tmp_path, filename="flow-package.json"))
    destination = tmp_path / "clips"
    assert provider.download(job.job_id, destination) == destination
    assert len(list(destination.glob("*.mp4"))) == 1


def test_registry_registers_only_google_flow():
    registry = AnimationProviderRegistry.with_free_first_defaults()
    assert isinstance(registry.get("GOOGLE_FLOW_CLI"), GoogleFlowCLIProvider)
    assert set(registry._providers) == {"google_flow_cli"}
