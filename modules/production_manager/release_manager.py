"""Serialised weekly release packages with continuity bridges and shared-footage reuse."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any

DEFAULT_BEATS = ("hook", "first_clue", "escalation", "reversal", "cliffhanger")

def build_weekly_release_package(release: dict[str, Any], *, short_story_beats: list[str],
                                 weekend_cliffhanger: str, next_week_teaser: str) -> dict[str, Any]:
    """Build an editorial release manifest without altering approved story content."""
    if not isinstance(release, dict) or not release.get("episode_key") or not release.get("content"):
        raise ValueError("A persisted weekly release with content items is required.")
    items = list(release["content"])
    shorts = [item for item in items if item.get("content_type") == "short"]
    compilations = [item for item in items if item.get("content_type") == "compilation"]
    if len(shorts) != 5 or len(compilations) != 1 or len(items) != 6:
        raise ValueError("A serial release package requires five Shorts and one compilation.")
    if len(short_story_beats) != 5 or any(not str(beat).strip() for beat in short_story_beats):
        raise ValueError("Provide exactly five non-empty story beats, one for each weekday Short.")
    if not weekend_cliffhanger.strip() or not next_week_teaser.strip():
        raise ValueError("Weekend cliffhanger and next-week teaser are required.")
    dates = [item.get("publish_date") for item in items]
    if any(not value for value in dates) or len(set(dates)) != 6:
        raise ValueError("All six release items need distinct publish dates.")
    groups = {item.get("source_footage_group") or release.get("footage_group") for item in items}
    groups.discard(None)
    if len(groups) > 1:
        raise ValueError("All weekly items must reference the same source footage group.")
    shorts.sort(key=lambda item: item["publish_date"])
    compilation = compilations[0]
    if compilation["publish_date"] <= shorts[-1]["publish_date"]:
        raise ValueError("Weekend compilation must follow all five weekday Shorts.")
    weekday_plan = []
    for index, (item, beat) in enumerate(zip(shorts, short_story_beats)):
        expected_date = item["publish_date"]
        weekday_plan.append({
            "day_number": index + 1, "publish_date": expected_date,
            "content_key": item["content_key"], "title": item["title"],
            "story_beat": str(beat).strip(),
            "continuity_instruction": "Preserve established character, location, object and timeline facts.",
        })
    return {
        "schema_version": 1, "episode_key": release["episode_key"],
        "episode_title": release.get("title", ""),
        "source_footage_group": next(iter(groups), release.get("footage_group")),
        "weekday_shorts": weekday_plan,
        "weekend_compilation": {
            "content_key": compilation["content_key"], "title": compilation["title"],
            "publish_date": compilation["publish_date"],
            "assembly_order": [item["content_key"] for item in shorts],
            "reuse_source_footage_group": next(iter(groups), release.get("footage_group")),
            "editorial_note": "Re-edit as one coherent episode: remove repeated Short outros, repair transitions, preserve chronology, and add no unapproved scenes.",
        },
        "serial_continuity": {
            "weekend_cliffhanger": weekend_cliffhanger.strip(),
            "next_week_teaser": next_week_teaser.strip(),
            "handoff_rule": "Next week's opening must pay off or directly investigate this unresolved beat; do not contradict established canon.",
        },
        "publishing_policy": "Draft plan only. Human review, rights clearance, platform checks and explicit publishing approval remain required.",
    }


def link_consecutive_weeks(current: dict[str, Any], following: dict[str, Any]) -> dict[str, str]:
    """Validate and return the editorial handoff between consecutive weekly packages."""
    if not current.get("serial_continuity", {}).get("weekend_cliffhanger"):
        raise ValueError("Current week has no weekend cliffhanger.")
    if not following.get("serial_continuity", {}).get("next_week_teaser"):
        raise ValueError("Following week has no next-week teaser.")
    if current.get("episode_key") == following.get("episode_key"):
        raise ValueError("Consecutive weeks must have distinct episode keys.")
    return {
        "from_episode": current["episode_key"],
        "to_episode": following["episode_key"],
        "unresolved_cliffhanger": current["serial_continuity"]["weekend_cliffhanger"],
        "next_week_opening_teaser": following["serial_continuity"]["next_week_teaser"],
        "review_required": "Confirm the next-week opening directly addresses the previous cliffhanger without breaking canon.",
    }


def save_release_package(package: dict[str, Any], output_path: str | Path) -> Path:
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target
