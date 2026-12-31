from modules.director.asset_manager import AssetProductionManager
from modules.director.core import DirectorCore, OfflineConceptProvider
from modules.director.memory import DirectorMemory
from modules.director.narrative_review import NarrativeReviewReport, ReviewFinding
from modules.director.orchestrator import AutonomousProductionOrchestrator
from modules.director.screenplay_engine import OfflineScreenplayProvider, ScreenplayEngine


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
