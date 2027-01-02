"""Forecast a month of Google Flow work from the locally recorded verified balance.

This module is planning-only. It never contacts Google Flow or submits generations.
"""
from __future__ import annotations

import argparse
import json
from calendar import monthrange
from datetime import date
from typing import Any

from modules.production_manager.google_flow_budget import GoogleFlowBudgetInput, build_monthly_plan
from modules.production_manager.store import ProductionStore


def build_plan_from_verified_budget(
    store: ProductionStore,
    *,
    start_date: date,
    planning_days: int,
    credits_per_generation: int,
    unique_clips_per_week: int,
    expected_attempts_per_clip: int = 1,
    shorts_per_week: int = 5,
) -> dict[str, Any]:
    """Build a forecast using only the latest saved, manually verified budget."""
    budget = store.dashboard_snapshot()["latest_budget"]
    if budget is None:
        raise ValueError("No verified Google Flow balance is saved. Record it in the Production Desk first.")
    if budget["month"] != start_date.strftime("%Y-%m"):
        raise ValueError(
            f"Saved balance is for {budget['month']}; start_date must be in that same month."
        )
    expiry_value = budget.get("credits_expire_on")
    if not expiry_value:
        raise ValueError(
            "Credit expiry is not recorded. Save the verified expiry date before forecasting."
        )
    plan = build_monthly_plan(GoogleFlowBudgetInput(
        start_date=start_date,
        planning_days=planning_days,
        available_credits=int(budget["credits_granted"]),
        credits_expire_on=date.fromisoformat(expiry_value),
        credits_per_generation=credits_per_generation,
        unique_clips_per_week=unique_clips_per_week,
        reserve_percent=float(budget["reserve_percent"]),
        expected_attempts_per_clip=expected_attempts_per_clip,
        shorts_per_week=shorts_per_week,
    ))
    result = plan.to_dict()
    result["budget_source"] = {
        "month": budget["month"],
        "verified_at": budget["verified_at"],
        "credits_expire_on": expiry_value,
        "source": "local Production Desk; manually verified by user",
    }
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create a planning-only Google Flow month forecast from the saved verified balance."
    )
    parser.add_argument("--start-date", required=True, type=date.fromisoformat, help="YYYY-MM-DD")
    parser.add_argument("--days", type=int, default=None, help="Planning window (1-31); defaults to month end")
    parser.add_argument("--credits-per-generation", required=True, type=int,
                        help="Exact cost shown by Google Flow for the chosen model/settings")
    parser.add_argument("--unique-clips-per-week", required=True, type=int,
                        help="Unique source clips needed for one week's connected Shorts/compilation")
    parser.add_argument("--attempts-per-clip", type=int, default=1,
                        help="Expected attempts per unique clip, including retries")
    parser.add_argument("--shorts-per-week", type=int, default=5)
    parser.add_argument("--database", default="data/production.db")
    args = parser.parse_args(argv)

    days_in_month = monthrange(args.start_date.year, args.start_date.month)[1]
    days = args.days if args.days is not None else days_in_month - args.start_date.day + 1
    try:
        result = build_plan_from_verified_budget(
            ProductionStore(args.database),
            start_date=args.start_date,
            planning_days=days,
            credits_per_generation=args.credits_per_generation,
            unique_clips_per_week=args.unique_clips_per_week,
            expected_attempts_per_clip=args.attempts_per_clip,
            shorts_per_week=args.shorts_per_week,
        )
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
