from datetime import date

import pytest

from modules.director.screenplay import Screenplay, ScreenplayScene
from modules.production_manager.episode_packager import build_episode_release


def artifact(scene_count=5, teaser="அடுத்த வாரம்: அந்தக் கதவுக்குப் பின்னால் யார் இருக்கிறார்கள்?"):
    scenes = [
        ScreenplayScene(
            number=index,
            heading=f"உள். வீடு - காட்சி {index}",
            visual_action=f"ஆதிரை தடயம் {index}ஐ கண்டுபிடிக்கிறாள்.",
            emotional_beat=f"பயம் {index} அதிகரிக்கிறது.",
            camera_direction="மெதுவான நெருக்கக் காட்சி.",
        )
        for index in range(1, scene_count + 1)
    ]
    screenplay = Screenplay(
        episode_id="episode-weekly-001", title="மூடிய வீடு", genre="horror",
        language="ta", hook="அந்த வீட்டில் யாரும் இல்லையென்று நினைத்தார்கள்.",
        scenes=scenes, ending="கடைசி கதவு தானாகத் திறந்தது.",
        next_week_teaser=teaser,
    )
    return {
        "run": {
            "episode": {
                "episode_id": "episode-weekly-001", "title": "மூடிய வீடு",
                "logline": "ஒரு பழைய வீடு இரவில் பதில் சொல்கிறது.",
                "characters": [{"name": "ஆதிரை"}],
            },
            "screenplay": screenplay.to_dict(),
        }
    }


def test_builds_five_weekday_shorts_and_shared_weekend_compilation():
    result = build_episode_release(artifact(), date(2027, 1, 4))
    release = result["weekly_release"]
    assert len(release["weekday_shorts"]) == 5
    assert len(result["youtube_metadata"]) == 6
    assert [item["scene_numbers"] for item in result["short_video_plan"]] == [[1], [2], [3], [4], [5]]
    assert release["weekend_compilation"]["reuse_source_footage_group"] == release["source_footage_group"]
    assert result["compilation_video_plan"]["ending_cliffhanger"] == "கடைசி கதவு தானாகத் திறந்தது."
    assert result["compilation_video_plan"]["next_week_teaser"].startswith("அடுத்த வாரம்")


def test_release_plan_requires_five_scenes():
    with pytest.raises(ValueError, match="at least five scenes"):
        build_episode_release(artifact(scene_count=4), date(2027, 1, 4))


def test_release_plan_requires_director_generated_next_week_teaser():
    with pytest.raises(ValueError, match="next_week_teaser"):
        build_episode_release(artifact(teaser="  "), date(2027, 1, 4))


def test_release_plan_requires_monday_start():
    with pytest.raises(ValueError, match="Monday"):
        build_episode_release(artifact(), date(2027, 1, 5))



def test_non_horror_episode_gets_genre_correct_metadata_and_flow_instructions():
    data = artifact()
    data["run"]["screenplay"]["genre"] = "romance"
    result = build_episode_release(data, date(2027, 1, 4))
    pack = next(iter(result["youtube_metadata"].values()))
    assert "Tamil Romance" in pack["title"]
    assert any("Tamil romance" in tag for tag in pack["tags"])
    assert not any("horror" in tag.casefold() for tag in pack["tags"])
    assert "Google Flow" in result["short_video_plan"][0]["assembly"]
