"""Create the autonomous five-Shorts plus weekend-compilation release package."""
from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from modules.director.screenplay import Screenplay
from modules.production_manager.publishing_pack import build_publishing_pack
from modules.production_manager.release_manager import (
    build_weekly_release_package, save_release_package,
)


def build_episode_release(
    production_artifact: dict[str, Any],
    week_start: date,
    *,
    series_name: str = "Tamil Horror Series",
) -> dict[str, Any]:
    """Derive five sequential Short story parts and metadata from the Director's screenplay."""
    run = production_artifact.get("run", production_artifact)
    episode = run.get("episode")
    screenplay_data = run.get("screenplay")
    if not isinstance(episode, dict) or not isinstance(screenplay_data, dict):
        raise ValueError("Production artifact must contain an episode and screenplay.")
    if week_start.weekday() != 0:
        raise ValueError("week_start must be a Monday.")
    screenplay = Screenplay.from_dict(screenplay_data)
    if len(screenplay.scenes) < 5:
        raise ValueError("The Director must produce at least five scenes for five distinct weekday Shorts.")
    teaser = screenplay.next_week_teaser.strip()
    if not teaser:
        raise ValueError("Screenplay is missing the Director-generated next_week_teaser.")

    episode_key = str(episode.get("episode_id") or screenplay.episode_id)
    episode_title = str(episode.get("title") or screenplay.title)
    footage_group = f"{episode_key}-shared-footage"
    scenes = screenplay.scenes
    # Partition all scenes into five consecutive parts, preserving scene order.
    groups: list[list[Any]] = []
    for index in range(5):
        start = index * len(scenes) // 5
        end = (index + 1) * len(scenes) // 5
        groups.append(scenes[start:end])

    short_titles = [f"{episode_title} — பகுதி {index + 1}" for index in range(5)]
    content = []
    for index, title in enumerate(short_titles):
        content.append({
            "content_key": f"{episode_key}-short-{index + 1:02d}",
            "content_type": "short",
            "title": title,
            "publish_date": (week_start + timedelta(days=index)).isoformat(),
            "source_footage_group": footage_group,
        })
    compilation_key = f"{episode_key}-weekend-compilation"
    content.append({
        "content_key": compilation_key,
        "content_type": "compilation",
        "title": f"{episode_title} — முழு அத்தியாயம்",
        "publish_date": (week_start + timedelta(days=5)).isoformat(),
        "source_footage_group": footage_group,
    })
    release = {
        "episode_key": episode_key,
        "title": episode_title,
        "footage_group": footage_group,
        "content": content,
    }
    story_beats = [
        " ".join(part for part in (
            screenplay.hook if index == 0 else "",
            " ".join(
                f"{scene.heading}. {scene.visual_action} {scene.emotional_beat}"
                for scene in group
            ),
        ) if part).strip()
        for index, group in enumerate(groups)
    ]
    weekly = build_weekly_release_package(
        release,
        short_story_beats=story_beats,
        weekend_cliffhanger=screenplay.ending,
        next_week_teaser=teaser,
    )

    genre = screenplay.genre.casefold()
    genre_keywords = {
        "horror": ["தமிழ் திகில்", "Tamil horror"],
        "mystery": ["தமிழ் மர்மம்", "Tamil mystery"],
        "comedy": ["தமிழ் நகைச்சுவை", "Tamil comedy"],
        "fantasy": ["தமிழ் கற்பனை", "Tamil fantasy"],
        "science_fiction": ["அறிவியல் புனைகதை", "Tamil sci-fi"],
        "drama": ["தமிழ் நாடகம்", "Tamil drama"],
        "romance": ["தமிழ் காதல்", "Tamil romance"],
        "adventure": ["தமிழ் சாகசம்", "Tamil adventure"],
    }
    if genre not in genre_keywords:
        raise ValueError(f"Unsupported screenplay genre for release metadata: {genre}")
    metadata: dict[str, Any] = {}
    short_video_plan: list[dict[str, Any]] = []
    for index, (item, beat, group) in enumerate(zip(weekly["weekday_shorts"], story_beats, groups), start=1):
        pack = build_publishing_pack(
            title=item["title"], synopsis=beat, series_name=series_name,
            content_format="short",
            keywords=[*genre_keywords[genre], "Kadhoviyam original story"],
            genre=genre,
            character_names=[character["name"] for character in episode.get("characters", [])],
            episode_number=index,
        )
        metadata[item["content_key"]] = pack.to_dict()
        short_video_plan.append({
            "content_key": item["content_key"],
            "scene_numbers": [scene.number for scene in group],
            "source_footage_group": footage_group,
            "story_beat": beat,
            "assembly": "Use the scene-matched Google Flow clips and corresponding scene voice/subtitles; keep the ending hook intact.",
        })

    compilation_pack = build_publishing_pack(
        title=episode_title,
        synopsis=str(episode.get("logline") or screenplay.hook),
        series_name=series_name,
        content_format="compilation",
        keywords=[*genre_keywords[genre], "Kadhoviyam full story"],
        genre=genre,
        character_names=[character["name"] for character in episode.get("characters", [])],
    )
    metadata[compilation_key] = compilation_pack.to_dict()
    return {
        "weekly_release": weekly,
        "short_video_plan": short_video_plan,
        "compilation_video_plan": {
            "content_key": compilation_key,
            "source_footage_group": footage_group,
            "assembly_order": [item["content_key"] for item in weekly["weekday_shorts"]],
            "ending_cliffhanger": screenplay.ending,
            "next_week_teaser": teaser,
            "note": "The compilation reuses the same weekly footage; it is not a second independent generation.",
        },
        "youtube_metadata": metadata,
        "publishing_policy": "Metadata and release schedule are drafts. Upload only after final-video review and explicit publishing approval.",
    }


def create_episode_release_files(
    artifact_path: str | Path,
    week_start: date,
    output_directory: str | Path = "output/releases",
    *,
    series_name: str = "Tamil Horror Series",
) -> dict[str, Path]:
    artifact_file = Path(artifact_path).expanduser()
    artifact = json.loads(artifact_file.read_text(encoding="utf-8-sig"))
    package = build_episode_release(artifact, week_start, series_name=series_name)
    root = Path(output_directory).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    weekly_path = save_release_package(package["weekly_release"], root / "weekly-release.json")
    plan_path = root / "weekly-video-plan.json"
    plan_path.write_text(json.dumps({
        "short_video_plan": package["short_video_plan"],
        "compilation_video_plan": package["compilation_video_plan"],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    metadata_path = root / "youtube-metadata.json"
    metadata_path.write_text(json.dumps(package["youtube_metadata"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"weekly_release": weekly_path, "video_plan": plan_path, "metadata": metadata_path}


def main() -> int:
    parser = argparse.ArgumentParser(description="Create five weekday Short plans and a weekend compilation plan.")
    parser.add_argument("--artifact", required=True, help="Production JSON artifact written by the Director")
    parser.add_argument("--week-start", help="Optional Monday date in YYYY-MM-DD format; defaults to the next Monday")
    parser.add_argument("--output", default="output/releases")
    parser.add_argument("--series-name", default="Tamil Horror Series")
    args = parser.parse_args()
    if args.week_start:
        try:
            week_start = date.fromisoformat(args.week_start)
        except ValueError:
            parser.error("--week-start must use YYYY-MM-DD.")
    else:
        today = date.today()
        days_until_monday = (7 - today.weekday()) % 7 or 7
        week_start = today + timedelta(days=days_until_monday)
    outputs = create_episode_release_files(
        args.artifact, week_start, args.output, series_name=args.series_name
    )
    for label, path in outputs.items():
        print(f"{label}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
