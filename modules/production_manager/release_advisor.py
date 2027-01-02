"""Join verified Google Flow capacity to the actual weekly release calendar."""
from __future__ import annotations

from datetime import date
from typing import Any

from modules.production_manager.google_flow_forecast import build_plan_from_verified_budget
from modules.production_manager.store import ProductionStore


def build_release_calendar_advice(
    store: ProductionStore,
    *,
    start_date: date,
    planning_days: int,
    credits_per_generation: int,
    unique_clips_per_week: int,
    expected_attempts_per_clip: int = 1,
) -> dict[str, Any]:
    """Overlay funded forecast weeks with the release items already on the calendar."""
    forecast = build_plan_from_verified_budget(
        store,
        start_date=start_date,
        planning_days=planning_days,
        credits_per_generation=credits_per_generation,
        unique_clips_per_week=unique_clips_per_week,
        expected_attempts_per_clip=expected_attempts_per_clip,
    )
    schedule = store.dashboard_snapshot()["content_schedule"]
    advice: list[dict[str, Any]] = []
    for week in forecast["weeks"]:
        start = date.fromisoformat(week["start_date"])
        end = date.fromisoformat(week["end_date"])
        items = [
            item for item in schedule
            if item.get("publish_date")
            and start <= date.fromisoformat(item["publish_date"]) <= end
        ]
        shorts = sum(item["content_type"] == "short" for item in items)
        compilations = sum(item["content_type"] == "compilation" for item in items)
        if not items:
            status = "no_release_plan"
            recommendation = "Create a weekly release plan; no uploads are being promised."
        elif shorts < 5 or compilations < 1:
            status = "incomplete_release_calendar"
            recommendation = "Complete the five weekday Shorts and one weekend compilation."
        elif week["status"] != "production_funded":
            status = "release_plan_unfunded"
            recommendation = "Keep the calendar as a draft; defer generation and protect the reserve."
        else:
            status = "calendar_funded"
            recommendation = "Calendar and credit forecast align. Review scripts, rights and quality before approval."
        advice.append({
            "week_number": week["week_number"],
            "start_date": week["start_date"],
            "end_date": week["end_date"],
            "forecast_status": week["status"],
            "calendar_status": status,
            "shorts_planned": shorts,
            "compilations_planned": compilations,
            "scheduled_items": len(items),
            "estimated_credits": week["estimated_credits"],
            "recommendation": recommendation,
        })

    return {
        "budget_source": forecast["budget_source"],
        "credits_available": forecast["credits_available"],
        "reserve_credits": forecast["reserve_credits"],
        "complete_weeks_funded": forecast["complete_weeks"],
        "weeks": advice,
        "warnings": list(forecast["warnings"]),
        "safety": "Planning only. No Google Flow jobs are submitted and no content is published.",
    }
