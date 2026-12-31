from datetime import date

import pytest

from modules.production_manager.store import ProductionStore
from modules.production_manager.workflow import ReleaseWorkflow


def test_weekly_release_links_five_shorts_and_compilation_to_shared_footage(tmp_path):
    store = ProductionStore(tmp_path / "production.db")
    workflow = ReleaseWorkflow(store)
    release = workflow.create_week(
        episode_key="week-01",
        title="The House Woke",
        week_start=date(2027, 1, 4),
        short_titles=["Hook", "Clue", "Footsteps", "Warning", "Reveal"],
        shot_estimates=[("shot-01", "Doorway push-in", 30)],
    )
    assert len(release.content) == 6
    assert [item.content_type for item in release.content].count("short") == 5
    assert release.content[-1].content_type == "compilation"
    assert len({release.footage_group}) == 1
    assert store.dashboard_snapshot()["counts"]["content_items"] == 6
    assert store.dashboard_snapshot()["counts"]["shots"] == 1


def test_weekly_release_rejects_wrong_short_count(tmp_path):
    workflow = ReleaseWorkflow(ProductionStore(tmp_path / "production.db"))
    with pytest.raises(ValueError, match="exactly five"):
        workflow.create_week(
            episode_key="week-bad", title="Bad week", week_start=date(2027, 1, 4),
            short_titles=["Only one"],
        )


def test_weekly_release_persists_shot_estimates(tmp_path):
    store = ProductionStore(tmp_path / "shots.db")
    workflow = ReleaseWorkflow(store)
    workflow.create_week(
        episode_key="week-shots", title="Shot plan", week_start=date(2027, 1, 4),
        short_titles=["One", "Two", "Three", "Four", "Five"],
        shot_estimates=[("shot-a", "Aathirai turns toward the door", 30)],
    )
    assert store.dashboard_snapshot()["counts"]["shots"] == 1


def test_weekly_release_rejects_invalid_shot_estimate(tmp_path):
    workflow = ReleaseWorkflow(ProductionStore(tmp_path / "invalid-shots.db"))
    with pytest.raises(ValueError, match="non-negative integers"):
        workflow.create_week(
            episode_key="week-invalid-shots", title="Invalid", week_start=date(2027, 1, 4),
            short_titles=["One", "Two", "Three", "Four", "Five"],
            shot_estimates=[("shot-x", "Invalid credit cost", -1)],
        )


def test_weekly_release_requires_monday_start(tmp_path):
    workflow = ReleaseWorkflow(ProductionStore(tmp_path / "not-monday.db"))
    with pytest.raises(ValueError, match="Monday"):
        workflow.create_week(
            episode_key="week-not-monday", title="Wrong day", week_start=date(2027, 1, 5),
            short_titles=["One", "Two", "Three", "Four", "Five"],
        )
