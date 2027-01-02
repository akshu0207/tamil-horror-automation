"""Credit-aware monthly production planning for Google Flow.

Google Flow credit costs and free-account allowances vary by model, settings, account,
and promotion. The planner therefore requires values read from the user's
current Google Flow workspace and never assumes a universal free-credit grant.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, timedelta
from math import floor
from typing import Any


@dataclass(frozen=True)
class GoogleFlowBudgetInput:
    start_date: date
    planning_days: int
    available_credits: int
    credits_expire_on: date
    credits_per_generation: int
    unique_clips_per_week: int
    reserve_percent: float = 15.0
    expected_attempts_per_clip: int = 1
    shorts_per_week: int = 5

    def validate(self) -> None:
        if not 1 <= self.planning_days <= 31:
            raise ValueError("planning_days must be between 1 and 31.")
        if self.available_credits < 0:
            raise ValueError("available_credits cannot be negative.")
        if self.credits_per_generation < 1:
            raise ValueError("credits_per_generation must be verified and positive.")
        if self.unique_clips_per_week < 1 or self.expected_attempts_per_clip < 1:
            raise ValueError("clip count and expected attempts must be positive.")
        if self.shorts_per_week < 1:
            raise ValueError("shorts_per_week must be positive.")
        if not 0 <= self.reserve_percent < 100:
            raise ValueError("reserve_percent must be in [0, 100).")


@dataclass(frozen=True)
class ProductionWeek:
    week_number: int
    start_date: str
    end_date: str
    status: str
    planned_unique_clips: int
    estimated_credits: int
    shorts_target: int
    weekend_episode: bool
    note: str


@dataclass(frozen=True)
class GoogleFlowMonthlyPlan:
    start_date: str
    end_date: str
    credits_available: int
    reserve_credits: int
    spendable_credits: int
    credits_per_unique_clip: int
    affordable_unique_clips: int
    complete_weeks: int
    weeks: tuple[ProductionWeek, ...]
    assumptions: dict[str, Any]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_monthly_plan(config: GoogleFlowBudgetInput) -> GoogleFlowMonthlyPlan:
    """Fund complete weekly releases only when the verified budget permits.

    Shorts and the weekend compilation reuse one source-footage set; they are
    not budgeted as six independent Google Flow productions.
    """
    config.validate()
    end_date = config.start_date + timedelta(days=config.planning_days - 1)
    reserve = floor(config.available_credits * config.reserve_percent / 100)
    per_clip = config.credits_per_generation * config.expected_attempts_per_clip
    affordable = max(0, config.available_credits - reserve) // per_clip
    weekly_cost = config.unique_clips_per_week * per_clip
    remaining = max(0, config.available_credits - reserve)
    weeks: list[ProductionWeek] = []
    warnings: list[str] = []

    cursor = config.start_date
    number = 1
    while cursor <= end_date:
        finish = min(cursor + timedelta(days=6), end_date)
        credit_days = max(0, (min(finish, config.credits_expire_on) - cursor).days + 1) if cursor <= config.credits_expire_on else 0
        complete_credit_window = credit_days == (finish - cursor).days + 1
        complete_release_week = (finish - cursor).days + 1 == 7
        funded = complete_credit_window and complete_release_week and remaining >= weekly_cost
        if funded:
            remaining -= weekly_cost
            status = "production_funded"
            note = "One shared footage set funds weekday Shorts and the weekend compilation."
        elif not complete_credit_window:
            status = "credit_window_limited"
            note = "Credits expire during or before this week; renewal is not assumed."
        else:
            status = "production_only"
            note = "Build scripts, reusable assets and edits; do not promise a full release week."
        weeks.append(ProductionWeek(
            week_number=number, start_date=cursor.isoformat(), end_date=finish.isoformat(),
            status=status, planned_unique_clips=config.unique_clips_per_week if funded else 0,
            estimated_credits=weekly_cost if funded else 0,
            shorts_target=config.shorts_per_week if funded else 0,
            weekend_episode=funded, note=note,
        ))
        cursor = finish + timedelta(days=1)
        number += 1

    funded_count = sum(w.status == "production_funded" for w in weeks)
    if config.available_credits == 0:
        warnings.append("No verified credits entered; no Google Flow generations are scheduled.")
    if config.credits_expire_on < end_date:
        warnings.append("Some credits expire before this planning window ends.")
    if not funded_count:
        warnings.append("No complete release week is funded; protect quality instead of forcing uploads.")
    if config.expected_attempts_per_clip == 1:
        warnings.append("One attempt per clip is optimistic; increase retries when planning difficult shots.")
    warnings.append("Recheck the credit cost shown by Google Flow immediately before every generation.")

    return GoogleFlowMonthlyPlan(
        start_date=config.start_date.isoformat(), end_date=end_date.isoformat(),
        credits_available=config.available_credits, reserve_credits=reserve,
        spendable_credits=affordable * per_clip, credits_per_unique_clip=per_clip,
        affordable_unique_clips=affordable, complete_weeks=funded_count,
        weeks=tuple(weeks),
        assumptions={
            "credits_expire_on": config.credits_expire_on.isoformat(),
            "credits_per_generation": config.credits_per_generation,
            "expected_attempts_per_clip": config.expected_attempts_per_clip,
            "unique_clips_per_week": config.unique_clips_per_week,
            "shorts_per_week": config.shorts_per_week,
            "shorts_and_weekend_episode_reuse_same_footage": True,
            "reserve_percent": config.reserve_percent,
        },
        warnings=tuple(warnings),
    )
