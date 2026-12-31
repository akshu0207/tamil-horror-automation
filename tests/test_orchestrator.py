from modules.director.asset_manager import AssetProductionManager
from modules.director.core import DirectorCore, OfflineConceptProvider
from modules.director.character_profiles import load_character_profile
from modules.director.memory import DirectorMemory
from modules.director.narrative_review import NarrativeReviewReport, ReviewFinding
from modules.director.orchestrator import AutonomousProductionOrchestrator
from modules.director.screenplay_engine import OfflineScreenplayProvider, ScreenplayEngine
from modules.director.visual_asset_engine import VisualAssetEngine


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
    assert result.asset_audit["ready_count"] > 0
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
