from datetime import date

from modules.production_manager.release_advisor import build_release_calendar_advice
from modules.production_manager.store import ProductionStore
from modules.production_manager.workflow import ReleaseWorkflow


def make_store(tmp_path, credits=500):
    store = ProductionStore(tmp_path / "production.db")
    store.record_budget(
        "2027-01", credits, credits_expire_on="2027-01-31",
        reserve_percent=20, verified=True,
    )
    return store


def advise(store, clips=8):
    return build_release_calendar_advice(
        store, start_date=date(2027, 1, 4), planning_days=28,
        credits_per_generation=10, unique_clips_per_week=clips,
    )


def add_week(store, key, monday):
    return ReleaseWorkflow(store).create_week(
        episode_key=key, title=key, week_start=date.fromisoformat(monday),
        short_titles=[f"{key} short {n}" for n in range(1, 6)],
    )


def test_calendar_advice_identifies_funded_release_week(tmp_path):
    store = make_store(tmp_path)
    add_week(store, "week-one", "2027-01-04")
    result = advise(store)
    assert result["weeks"][0]["calendar_status"] == "calendar_funded"
    assert result["weeks"][0]["shorts_planned"] == 5
    assert result["weeks"][0]["compilations_planned"] == 1


def test_calendar_advice_flags_missing_release_plan(tmp_path):
    result = advise(make_store(tmp_path))
    assert result["weeks"][0]["calendar_status"] == "no_release_plan"


def test_calendar_advice_flags_incomplete_calendar(tmp_path):
    store = make_store(tmp_path)
    episode_id = store.create_episode("partial", "Partial plan")
    store.add_content_item(
        episode_id, "partial-short", "short", "Only one short",
        source_footage_group="partial-footage", publish_date="2027-01-05",
    )
    result = advise(store)
    assert result["weeks"][0]["calendar_status"] == "incomplete_release_calendar"


def test_calendar_advice_does_not_mark_unfunded_calendar_ready(tmp_path):
    store = make_store(tmp_path, credits=0)
    add_week(store, "week-one", "2027-01-04")
    result = advise(store)
    assert result["weeks"][0]["calendar_status"] == "release_plan_unfunded"
    assert result["weeks"][0]["forecast_status"] != "production_funded"


def test_calendar_advice_keeps_release_and_forecast_weeks_separate(tmp_path):
    store = make_store(tmp_path)
    add_week(store, "week-two", "2027-01-11")
    result = advise(store)
    assert result["weeks"][0]["calendar_status"] == "no_release_plan"
    assert result["weeks"][1]["calendar_status"] == "calendar_funded"
