from datetime import date
import json
import pytest
from modules.production_manager.release_manager import (
    build_weekly_release_package, link_consecutive_weeks, save_release_package,
)
from modules.production_manager.store import ProductionStore
from modules.production_manager.workflow import ReleaseWorkflow


def make_release(tmp_path, key, monday):
    release = ReleaseWorkflow(ProductionStore(tmp_path / f"{key}.db")).create_week(
        episode_key=key, title=f"Episode {key}", week_start=date.fromisoformat(monday),
        short_titles=[f"{key} short {n}" for n in range(1, 6)],
    )
    data = release.to_dict()
    for item in data["content"]:
        item["source_footage_group"] = release.footage_group
    return data


def make_package(tmp_path, key, monday):
    return build_weekly_release_package(make_release(tmp_path, key, monday),
        short_story_beats=["hook", "clue", "escalation", "reversal", "cliffhanger"],
        weekend_cliffhanger="Aathirai hears her own voice from the locked room.",
        next_week_teaser="The first Short opens with the recording playing again.")


def test_weekly_package_orders_five_shorts_and_shared_compilation(tmp_path):
    package = make_package(tmp_path, "week-01", "2027-01-04")
    assert [x["story_beat"] for x in package["weekday_shorts"]] == [
        "hook", "clue", "escalation", "reversal", "cliffhanger"]
    assert package["weekend_compilation"]["assembly_order"] == [
        f"week-01-short-{n:02d}" for n in range(1, 6)]
    assert package["source_footage_group"] == "week-01-shared-footage"


def test_weekly_package_requires_exact_five_story_beats(tmp_path):
    release = make_release(tmp_path, "week-bad", "2027-01-04")
    with pytest.raises(ValueError, match="exactly five"):
        build_weekly_release_package(release, short_story_beats=["hook"],
            weekend_cliffhanger="mystery", next_week_teaser="answer")


def test_weekly_package_requires_cliffhanger_and_next_week_teaser(tmp_path):
    release = make_release(tmp_path, "week-bad2", "2027-01-04")
    with pytest.raises(ValueError, match="required"):
        build_weekly_release_package(release, short_story_beats=["a","b","c","d","e"],
            weekend_cliffhanger="", next_week_teaser="answer")


def test_weekly_package_rejects_different_footage_groups(tmp_path):
    release = make_release(tmp_path, "week-bad3", "2027-01-04")
    release["content"][0]["source_footage_group"] = "different"
    with pytest.raises(ValueError, match="same source footage"):
        build_weekly_release_package(release, short_story_beats=["a","b","c","d","e"],
            weekend_cliffhanger="mystery", next_week_teaser="answer")


def test_consecutive_week_link_carries_cliffhanger_forward(tmp_path):
    first = make_package(tmp_path, "week-01", "2027-01-04")
    second = make_package(tmp_path, "week-02", "2027-01-11")
    link = link_consecutive_weeks(first, second)
    assert link["from_episode"] == "week-01"
    assert link["unresolved_cliffhanger"] == first["serial_continuity"]["weekend_cliffhanger"]


def test_consecutive_week_link_rejects_missing_bridge():
    with pytest.raises(ValueError, match="no next-week teaser"):
        link_consecutive_weeks(
            {"episode_key":"one","serial_continuity":{"weekend_cliffhanger":"mystery"}},
            {"episode_key":"two","serial_continuity":{}},
        )


def test_release_package_persists_tamil_json(tmp_path):
    package = make_package(tmp_path, "week-tamil", "2027-01-04")
    path = save_release_package(package, tmp_path / "release.json")
    assert json.loads(path.read_text(encoding="utf-8"))["episode_key"] == "week-tamil"
