"""Release-calendar orchestration for connected Shorts and weekly compilations."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, timedelta
from typing import Iterable

from modules.production_manager.store import ProductionStore


@dataclass(frozen=True)
class PlannedContent:
    content_key: str
    content_type: str
    title: str
    publish_date: str


@dataclass(frozen=True)
class WeeklyRelease:
    episode_id: int
    episode_key: str
    title: str
    footage_group: str
    content: tuple[PlannedContent, ...]

    def to_dict(self) -> dict:
        return asdict(self)


class ReleaseWorkflow:
    """Create a six-slot release plan sharing one source-footage group.

    This plans a calendar only. It does not generate footage or publish videos.
    """

    def __init__(self, store: ProductionStore) -> None:
        self.store = store

    def create_week(
        self,
        *,
        episode_key: str,
        title: str,
        week_start: date,
        short_titles: Iterable[str],
        compilation_title: str | None = None,
        shot_estimates: Iterable[tuple[str, str, int]] = (),
    ) -> WeeklyRelease:
        titles = tuple(short_titles)
        if week_start.weekday() != 0:
            raise ValueError("week_start must be a Monday so the five Shorts map to weekdays.")
        if len(titles) != 5:
            raise ValueError("A weekly release requires exactly five weekday Short titles.")
        if any(not item.strip() for item in titles):
            raise ValueError("Short titles cannot be blank.")
        if not episode_key.strip() or not title.strip():
            raise ValueError("episode_key and title are required.")
        estimates = tuple(shot_estimates)
        for item in estimates:
            if len(item) != 3 or not str(item[0]).strip() or not str(item[1]).strip():
                raise ValueError("Each shot estimate needs a key, description and credit estimate.")
            if not isinstance(item[2], int) or item[2] < 0:
                raise ValueError("Shot credit estimates must be non-negative integers.")

        footage_group = f"{episode_key}-shared-footage"
        episode_id = self.store.create_episode(episode_key, title)
        planned: list[PlannedContent] = []
        for index, short_title in enumerate(titles):
            content_key = f"{episode_key}-short-{index + 1:02d}"
            publish_on = week_start + timedelta(days=index)
            self.store.add_content_item(
                episode_id, content_key, "short", short_title,
                source_footage_group=footage_group, publish_date=publish_on,
            )
            planned.append(PlannedContent(content_key, "short", short_title, publish_on.isoformat()))

        compilation_name = compilation_title or f"{title} — முழு அத்தியாயம்"
        compilation_key = f"{episode_key}-weekend-compilation"
        compilation_date = week_start + timedelta(days=5)
        self.store.add_content_item(
            episode_id, compilation_key, "compilation", compilation_name,
            source_footage_group=footage_group, publish_date=compilation_date,
        )
        planned.append(PlannedContent(
            compilation_key, "compilation", compilation_name, compilation_date.isoformat()
        ))

        for shot_key, description, estimated_credits in estimates:
            self.store.add_shot(episode_id, shot_key, description, estimated_credits)

        return WeeklyRelease(
            episode_id, episode_key, title, footage_group, tuple(planned)
        )
