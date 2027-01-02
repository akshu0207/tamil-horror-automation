from datetime import date

import pytest

from modules.production_manager.google_flow_budget import GoogleFlowBudgetInput, build_monthly_plan


def make_config(**changes):
    values = dict(
        start_date=date(2027, 1, 1), planning_days=30,
        available_credits=500, credits_expire_on=date(2027, 1, 31),
        credits_per_generation=10, unique_clips_per_week=8,
        reserve_percent=20, expected_attempts_per_clip=1, shorts_per_week=5,
    )
    values.update(changes)
    return GoogleFlowBudgetInput(**values)


def test_monthly_plan_funds_complete_weeks_from_verified_balance():
    plan = build_monthly_plan(make_config())
    assert plan.reserve_credits == 100
    assert plan.affordable_unique_clips == 40
    assert plan.complete_weeks == 4
    assert sum(week.shorts_target for week in plan.weeks) == 20


def test_shorts_and_weekend_compilation_reuse_one_footage_budget():
    plan = build_monthly_plan(make_config())
    assert plan.assumptions["shorts_and_weekend_episode_reuse_same_footage"] is True
    assert plan.weeks[0].estimated_credits == 80


def test_expired_credits_do_not_fund_later_weeks():
    plan = build_monthly_plan(make_config(credits_expire_on=date(2027, 1, 10)))
    assert plan.weeks[1].status == "credit_window_limited"
    assert any("expire" in warning for warning in plan.warnings)


def test_zero_credits_never_promises_a_release_week():
    plan = build_monthly_plan(make_config(available_credits=0))
    assert plan.complete_weeks == 0
    assert all(week.shorts_target == 0 for week in plan.weeks)


def test_retry_assumptions_reduce_generation_capacity():
    one_try = build_monthly_plan(make_config())
    two_tries = build_monthly_plan(make_config(expected_attempts_per_clip=2))
    assert two_tries.credits_per_unique_clip == 20
    assert two_tries.affordable_unique_clips < one_try.affordable_unique_clips


def test_invalid_credit_cost_is_rejected():
    with pytest.raises(ValueError, match="verified and positive"):
        build_monthly_plan(make_config(credits_per_generation=0))


def test_reserve_is_not_spent():
    plan = build_monthly_plan(make_config(available_credits=100, unique_clips_per_week=4))
    assert plan.reserve_credits == 20
    assert plan.spendable_credits <= 80


def test_planning_window_is_limited_to_one_month():
    with pytest.raises(ValueError, match="between 1 and 31"):
        build_monthly_plan(make_config(planning_days=32))
