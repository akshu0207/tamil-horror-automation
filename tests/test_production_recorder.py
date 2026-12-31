from modules.director.orchestrator import ProductionRun, StageResult
from modules.production_manager.recorder import ProductionRunRecorder
from modules.production_manager.store import ProductionStore
from modules.director.core import OfflineConceptProvider
from modules.director.memory import DirectorMemory
from modules.director.core import DirectorCore
from modules.director.screenplay_engine import OfflineScreenplayProvider, ScreenplayEngine
from modules.director.orchestrator import AutonomousProductionOrchestrator
from modules.director.character_profiles import load_character_profile


def test_recorder_persists_director_run_and_shot_plan(tmp_path):
    memory = DirectorMemory(tmp_path / "memory.db")
    director = DirectorCore(memory, OfflineConceptProvider())
    profile = load_character_profile("aathirai")
    orchestrator = AutonomousProductionOrchestrator(
        director, ScreenplayEngine(OfflineScreenplayProvider()),
        lead_character_profile=profile,
    )
    run = orchestrator.run()
    store = ProductionStore(tmp_path / "production.db")
    record = ProductionRunRecorder(store, tmp_path / "output").record(run)
    assert record["episode_key"] == run.episode.episode_id
    assert store.dashboard_snapshot()["counts"]["episodes"] == 1
    assert store.list_episodes()[0]["status"] == run.status
    assert store.dashboard_snapshot()["counts"]["shots"] == len(record["shot_records"])
    assert (tmp_path / "output" / f"{run.episode.episode_id}.json").is_file()


def test_recorder_rejects_failed_run_without_episode(tmp_path):
    from modules.production_manager.recorder import ProductionRunRecorder
    run = ProductionRun(None, None, None, None, None, None, [StageResult("concept", "failed")], "failed")
    try:
        ProductionRunRecorder(ProductionStore(tmp_path / "production.db")).record(run)
    except ValueError as exc:
        assert "without an episode" in str(exc)
    else:
        raise AssertionError("Expected missing episode to be rejected")
