from datetime import date

import pytest

from modules.production_manager.google_flow_forecast import build_plan_from_verified_budget
from modules.production_manager.store import ProductionStore


def saved_store(tmp_path, *, expiry="2027-01-31", month="2027-01", credits=500):
    store = ProductionStore(tmp_path / "production.db")
    store.record_budget(
        month, credits, credits_expire_on=expiry, reserve_percent=20, verified=True
    )
    return store


def test_forecast_uses_saved_verified_balance_and_reserve(tmp_path):
    store = saved_store(tmp_path)
    result = build_plan_from_verified_budget(
        store,
        start_date=date(2027, 1, 1),
        planning_days=31,
        credits_per_generation=10,
        unique_clips_per_week=8,
    )
    assert result["credits_available"] == 500
    assert result["reserve_credits"] == 100
    assert result["complete_weeks"] == 4
    assert result["budget_source"]["source"].startswith("local Production Desk")


def test_forecast_rejects_missing_saved_budget(tmp_path):
    with pytest.raises(ValueError, match="No verified Google Flow balance"):
        build_plan_from_verified_budget(
            ProductionStore(tmp_path / "empty.db"),
            start_date=date(2027, 1, 1),
            planning_days=31,
            credits_per_generation=10,
            unique_clips_per_week=8,
        )


def test_forecast_requires_recorded_expiry(tmp_path):
    store = saved_store(tmp_path, expiry=None)
    with pytest.raises(ValueError, match="expiry is not recorded"):
        build_plan_from_verified_budget(
            store,
            start_date=date(2027, 1, 1),
            planning_days=31,
            credits_per_generation=10,
            unique_clips_per_week=8,
        )


def test_forecast_rejects_budget_from_another_month(tmp_path):
    store = saved_store(tmp_path, month="2026-12")
    with pytest.raises(ValueError, match="same month"):
        build_plan_from_verified_budget(
            store,
            start_date=date(2027, 1, 1),
            planning_days=31,
            credits_per_generation=10,
            unique_clips_per_week=8,
        )


def test_forecast_respects_retry_assumptions(tmp_path):
    store = saved_store(tmp_path)
    one_try = build_plan_from_verified_budget(
        store, start_date=date(2027, 1, 1), planning_days=31,
        credits_per_generation=10, unique_clips_per_week=8,
    )
    two_tries = build_plan_from_verified_budget(
        store, start_date=date(2027, 1, 1), planning_days=31,
        credits_per_generation=10, unique_clips_per_week=8, expected_attempts_per_clip=2,
    )
    assert two_tries["affordable_unique_clips"] < one_try["affordable_unique_clips"]
