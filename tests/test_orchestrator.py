from modules.director.asset_manager import AssetProductionManager
from modules.director.core import DirectorCore, OfflineConceptProvider
from modules.director.character_profiles import load_character_profile
from modules.director.memory import DirectorMemory
from modules.director.narrative_review import NarrativeReviewReport, ReviewFinding
from modules.director.orchestrator import AutonomousProductionOrchestrator
from modules.director.screenplay_engine import OfflineScreenplayProvider, ScreenplayEngine

import pytest

from modules.director.visual_asset_engine import VisualAssetEngine
from modules.video_engine.jobs import AnimationJobStore
from modules.video_engine.providers import AnimationProviderRegistry, GoogleFlowCLIProvider


@pytest.fixture(autouse=True)
def mock_google_flow_generation(monkeypatch, tmp_path):
    from types import SimpleNamespace
    import modules.video_engine.providers.google_flow_cli as flow_module

    reference = tmp_path / "flow-reference.jpg"
    reference.write_bytes(b"reference-image")
    monkeypatch.setattr(
        GoogleFlowCLIProvider,
        "_resolve_reference",
        staticmethod(lambda shot, root: reference),
    )

    def fake_run(argv, **kwargs):
        output = __import__("pathlib").Path(argv[argv.index("--out-file") + 1])
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"mock-mp4")
        return SimpleNamespace(returncode=0, stdout="{}", stderr="")

    monkeypatch.setattr(flow_module.subprocess, "run", fake_run)


def make_orchestrator(tmp_path, **kwargs):
    memory = DirectorMemory(tmp_path / "director.sqlite3")
    director = DirectorCore(memory, OfflineConceptProvider())
    screenplay = ScreenplayEngine(OfflineScreenplayProvider())
    return AutonomousProductionOrchestrator(director, screenplay, **kwargs)


def test_orchestrator_runs_all_planning_stages_and_waits_for_assets(tmp_path):
    manager = AssetProductionManager(tmp_path / "assets.sqlite3")
    result = make_orchestrator(
        tmp_path, asset_manager=manager, asset_base=str(tmp_path)
    ).run()
    assert result.status == "awaiting_assets"
    assert result.episode is not None
    assert result.screenplay is not None
    assert result.review is not None
    assert result.direction is not None
    assert result.blueprint is not None
    assert result.asset_audit["missing"]


def test_orchestrator_reports_not_configured_asset_audit(tmp_path):
    result = make_orchestrator(tmp_path).run()
    assert result.status == "awaiting_asset_audit"
    assert result.stages[-1].status == "not_configured"


def test_orchestrator_stops_when_narrative_review_has_blocker(tmp_path):
    class BlockingReview:
        def review(self, episode, screenplay):
            return NarrativeReviewReport(
                screenplay.screenplay_id,
                findings=[
                    ReviewFinding(
                        "test", "blocker", "blocker", "Blocked", "evidence", "fix"
                    )
                ],
            )

    result = make_orchestrator(tmp_path, review_engine=BlockingReview()).run()
    assert result.status == "blocked_by_narrative_review"
    assert result.direction is None
    assert result.blueprint is None


def test_orchestrator_stops_if_screenplay_generation_fails(tmp_path):
    class BrokenScreenplay:
        def create(self, episode, *, world_id=None):
            raise RuntimeError("screenplay provider unavailable")

    memory = DirectorMemory(tmp_path / "director.sqlite3")
    director = DirectorCore(memory, OfflineConceptProvider())
    result = AutonomousProductionOrchestrator(director, BrokenScreenplay()).run()
    assert result.status == "failed"
    assert result.stages[-1].name == "screenplay"
    assert result.direction is None


def test_orchestrator_serializes_audit_report(tmp_path):
    result = make_orchestrator(tmp_path).run()
    payload = result.to_dict()
    assert payload["status"] == "awaiting_asset_audit"
    assert payload["episode"]["title"]
    assert payload["blueprint"]["asset_requirements"]



def test_orchestrator_generates_visual_assets_before_final_asset_audit(tmp_path):
    manager = AssetProductionManager(tmp_path / "assets.sqlite3")
    visual_engine = VisualAssetEngine(asset_manager=manager)
    result = make_orchestrator(
        tmp_path,
        asset_manager=manager,
        asset_base=str(tmp_path),
        visual_engine=visual_engine,
        visual_output_directory=str(tmp_path / "visuals"),
    ).run()

    assert result.visual_report is not None
    assert result.visual_report.success
    assert result.visual_report.generated
    assert result.stages[-1].name == "asset_audit"
    assert result.status == "awaiting_assets"
    assert result.asset_audit["ready_count"] == 0
    assert len(result.asset_audit["not_approved"]) == len(result.visual_report.generated)
    assert all(manager.get(key)["status"] == "placeholder" for key in result.visual_report.generated)
    assert result.asset_audit["missing"]
    assert result.to_dict()["visual_report"]["generated"] == result.visual_report.generated


def test_orchestrator_binds_configured_character_before_screenplay(tmp_path):
    profile = load_character_profile("aathirai")
    result = make_orchestrator(tmp_path, lead_character_profile=profile).run()

    assert result.episode.characters[0].character_id == "aathirai"
    assert result.episode.characters[0].name == "ஆதிரை"
    assert result.screenplay is not None
    assert all(
        line.character == "ஆதிரை"
        for scene in result.screenplay.scenes
        for line in scene.dialogue
    )
    assert any(stage.name == "character_binding" for stage in result.stages)
    assert result.direction.scenes[0].performances[0].character == "ஆதிரை"


def test_google_flow_export_has_no_intermediate_human_approval_gate(tmp_path):
    profile = load_character_profile("aathirai")
    store = AnimationJobStore(tmp_path / "animation-jobs.sqlite3")
    registry = AnimationProviderRegistry()
    registry.register(GoogleFlowCLIProvider(job_store=store))
    orchestrator = make_orchestrator(
        tmp_path, lead_character_profile=profile, animation_registry=registry,
        animation_output_directory=str(tmp_path / "flow"),
    )
    result = orchestrator.run()
    job = orchestrator.prepare_animation(result)
    assert job.status == "completed"


def test_google_flow_prompt_export_does_not_wait_for_generated_assets(tmp_path):
    profile = load_character_profile("aathirai")
    orchestrator = make_orchestrator(tmp_path, lead_character_profile=profile)
    result = orchestrator.run()
    assert result.status in {"awaiting_assets", "awaiting_asset_audit"}
    job = orchestrator.prepare_animation(result)
    assert job.status == "awaiting_manual_generation"


def test_animation_export_maps_blueprint_to_persistent_google_flow_job(tmp_path):
    profile = load_character_profile("aathirai")
    store = AnimationJobStore(tmp_path / "animation-jobs.sqlite3")
    registry = AnimationProviderRegistry()
    registry.register(GoogleFlowCLIProvider(job_store=store))
    orchestrator = make_orchestrator(
        tmp_path, lead_character_profile=profile, animation_registry=registry,
        animation_output_directory=str(tmp_path / "flow"),
    )
    result = orchestrator.run()
    job = orchestrator.prepare_animation(result)

    assert job.provider == "google_flow_cli"
    assert job.status == "awaiting_manual_generation"
    assert job.metadata["reserved_credit_budget"] > 0
    assert job.artifact_path.is_file()
    assert job.artifact_path.parent == tmp_path / "flow"
    assert store.get_job(job.job_id).episode_id == result.blueprint.episode_id
    import json
    package = json.loads(job.artifact_path.read_text(encoding="utf-8"))
    assert len(package["shots"]) == sum(len(scene.shots) for scene in result.blueprint.scenes)
    first_prompt = package["shots"][0]["prompt"]
    assert first_prompt.count("CHARACTER ID LOCK:") == 1
    assert first_prompt.count("SCENE ACTION:") == 1
    assert "Dialogue context:" not in first_prompt
    assert "Sound context for later post-production:" not in first_prompt
    assert "says in Tamil:" not in first_prompt


def test_standalone_animation_export_generates_a_canonical_lead_profile(tmp_path):
    import json

    store = AnimationJobStore(tmp_path / "animation-jobs.sqlite3")
    registry = AnimationProviderRegistry()
    registry.register(GoogleFlowCLIProvider(job_store=store))
    orchestrator = make_orchestrator(
        tmp_path,
        animation_registry=registry,
        animation_output_directory=str(tmp_path / "flow"),
        character_profile_directory=str(tmp_path / "character-profiles"),
    )
    result = orchestrator.run()

    job = orchestrator.prepare_animation(result)
    package = json.loads(job.artifact_path.read_text(encoding="utf-8"))
    lead = result.episode.characters[0]

    assert job.status == "awaiting_manual_generation"
    assert package["character_references"]
    assert lead.character_id in package["character_references"]
    assert (tmp_path / "character-profiles" / f"{lead.character_id}.json").is_file()


def test_orchestrator_creates_and_binds_director_generated_supporting_characters(tmp_path):
    from dataclasses import replace
    import json
    from modules.director.models import CharacterBlueprint
    from modules.director.screenplay import DialogueLine

    class MultiCastConceptProvider(OfflineConceptProvider):
        def generate_pitch(self, genre, *, avoid_titles, existing_character_names):
            pitch = super().generate_pitch(
                genre, avoid_titles=avoid_titles,
                existing_character_names=existing_character_names,
            )
            supporting = CharacterBlueprint(
                name="மாலா", role="supporting character",
                visual_identity="A 29-year-old Tamil woman with a long braid and green cotton saree.",
                personality=["protective"], voice_notes="Low, steady Tamil voice",
                character_id="mala-orchestrator-test",
            )
            return replace(pitch, characters=[pitch.characters[0], supporting])

    class MultiCastScreenplayProvider(OfflineScreenplayProvider):
        def generate_screenplay(self, episode, *, continuity_context=""):
            screenplay = super().generate_screenplay(
                episode, continuity_context=continuity_context
            )
            scenes = list(screenplay.scenes)
            scenes[0] = replace(
                scenes[0],
                visual_action=scenes[0].visual_action + " மாலா கதவின் அருகில் நிற்கிறாள்.",
                dialogue=scenes[0].dialogue + [
                    DialogueLine("மாலா", "அந்தக் கதவைத் திறக்காதே.", "அவசரமாக")
                ],
            )
            return replace(screenplay, scenes=scenes)

    profile = load_character_profile("aathirai")
    memory = DirectorMemory(tmp_path / "director.sqlite3")
    director = DirectorCore(memory, MultiCastConceptProvider())
    registry = AnimationProviderRegistry()
    registry.register(GoogleFlowCLIProvider(
        job_store=AnimationJobStore(tmp_path / "animation-jobs.sqlite3")
    ))
    orchestrator = AutonomousProductionOrchestrator(
        director, ScreenplayEngine(MultiCastScreenplayProvider()),
        lead_character_profile=profile,
        animation_registry=registry,
        animation_output_directory=str(tmp_path / "flow"),
        character_profile_directory=str(tmp_path / "character-profiles"),
    )
    result = orchestrator.run()
    job = orchestrator.prepare_animation(result)
    package = json.loads(job.artifact_path.read_text(encoding="utf-8"))
    shot = package["shots"][0]

    assert shot["character_ids"] == ["aathirai", "mala-orchestrator-test"]
    assert "mala-orchestrator-test" in package["character_references"]
    assert "மாலா" in shot["prompt"]
    assert (tmp_path / "character-profiles" / "mala-orchestrator-test.json").is_file()
