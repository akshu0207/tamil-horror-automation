from modules.story_engine.tamil_language_editor import validate_reviewed_story


def sample_story():
    narration = "நன வடடல தனயக இரககறன. இரவல ஒர கரல கடடத."

    return {
        "title": "இரவ கரல",
        "hook": "நன வடடல தனயக இரககறன.",
        "narration": narration,
        "ending": "இரவல ஒர கரல கடடத.",
        "concept": "A woman hears a mysterious voice.",
        "visual_beats": ["A woman standing in a dark room."]
    }


def test_valid_story():
    result = validate_reviewed_story(sample_story())
    assert result["valid"] is True


def test_missing_title():
    story = sample_story()
    story["title"] = ""

    result = validate_reviewed_story(story)
    assert result["valid"] is False


def test_hook_must_match_narration():
    story = sample_story()
    story["hook"] = "வற ஒர தடககம."

    result = validate_reviewed_story(story)
    assert result["valid"] is False


def test_ending_must_match_narration():
    story = sample_story()
    story["ending"] = "வற ஒர மடவ."

    result = validate_reviewed_story(story)
    assert result["valid"] is False


def test_visual_beats_must_be_list():
    story = sample_story()
    story["visual_beats"] = "A dark room"

    result = validate_reviewed_story(story)
    assert result["valid"] is False
