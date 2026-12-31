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
