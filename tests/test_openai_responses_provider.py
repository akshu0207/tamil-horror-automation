import json
from unittest.mock import patch

import pytest

from modules.director.models import CharacterBlueprint, EpisodePitch
from modules.director.openai_responses_provider import OpenAIResponsesCreativeProvider
from modules.director.usage_budget import UsageBudget


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload, ensure_ascii=False).encode("utf-8")


def response_for(data):
    return {
        "status": "completed",
        "usage": {"input_tokens": 1200, "output_tokens": 800},
        "output": [{
            "type": "message",
            "content": [{"type": "output_text", "text": json.dumps(data, ensure_ascii=False)}],
        }],
    }


def make_provider(tmp_path, **kwargs):
    kwargs.setdefault("allow_paid_usage", True)
    return OpenAIResponsesCreativeProvider(
        api_key="test-key", model="gpt-6.2-sol",
        base_url="https://example.test/v1",
        usage_budget=UsageBudget(tmp_path / "usage.sqlite3", monthly_budget_usd=5.0),
        **kwargs,
    )


def test_openai_responses_provider_generates_tamil_pitch_and_uses_structured_outputs(tmp_path):
    data = {
        "title": "நிழலின் மறுபக்கம்",
        "logline": "ஒரு பெண் தன் நிழல் தன்னைவிட முன்பே வீட்டுக்குத் திரும்புவதைப் பார்க்கிறாள்.",
        "premise": "ஒவ்வொரு மாலையும் அவளது நிழல் தனியாக வீட்டிற்குச் சென்று ஒரு அறையைத் திறக்கிறது.",
        "characters": [{
            "name": "மாலதி", "role": "protagonist",
            "visual_identity": "மழைநிறைந்த நீலச் சால்வை அணிந்த இளம் பெண்",
            "personality": ["ஆர்வம்", "பிடிவாதம்"],
            "voice_notes": "இயல்பான, வேகமான பேச்சுத் தமிழ்",
            "backstory": "சிறுவயதில் அந்த வீட்டை விட்டு வெளியேறியவர்.",
        }],
    }
    provider = make_provider(tmp_path)
    with patch(
        "modules.director.openai_responses_provider.urlopen",
        return_value=FakeResponse(response_for(data)),
    ) as mocked:
        pitch = provider.generate_pitch(
            "horror", avoid_titles=set(), existing_character_names=set(),
            audience_context="Continuation interest: viewers requested a follow-up; only continue if earned.",
        )

    request = mocked.call_args.args[0]
    payload = json.loads(request.data.decode("utf-8"))
    assert request.full_url == "https://example.test/v1/responses"
    assert payload["model"] == "gpt-6.2-sol"
    assert payload["max_output_tokens"] == 12000
    assert payload["text"]["format"]["type"] == "json_schema"
    assert payload["text"]["format"]["strict"] is True
    assert payload["store"] is False
    assert "Continuation interest" in payload["input"][1]["content"]
    assert pitch.title == "நிழலின் மறுபக்கம்"
    assert pitch.language == "ta"
    assert pitch.characters[0].name == "மாலதி"
    assert provider.usage_budget.month_to_date_usd() > 0


def test_openai_responses_provider_generates_screenplay_and_checks_character_names(tmp_path):
    pitch = EpisodePitch(
        title="இருள் அழைக்கும் வீடு", genre="horror", logline="ஒரு அழைப்பு",
        premise="ஒரு வீடு இரவில் பெயர்களை அழைக்கிறது.",
        characters=[CharacterBlueprint("மாலதி", "lead", "நீலச் சால்வை")],
    )
    data = {
        "hook": "வீட்டுக்குள் யாரோ அவள் பெயரை அழைக்கிறார்கள்.",
        "ending": "குரல் அவளுடைய எதிர்காலத்திலிருந்து வருகிறது.",
        "next_week_teaser": "அடுத்த வாரம் அந்தக் குரலின் முகம் தெரியும்.",
        "scenes": [{
            "heading": "உள். பழைய வீடு - இரவு",
            "visual_action": "மாலதி கதவை மெதுவாகத் திறக்கிறாள்.",
            "emotional_beat": "ஆர்வம் அச்சமாக மாறுகிறது.",
            "camera_direction": "மெதுவான டாலி-இன்.",
            "sound_cues": ["மரக்கதவு சத்தம்"],
            "dialogue": [{
                "character": "மாலதி", "text": "யார் என்னைக் கூப்பிட்டது?",
                "delivery": "மெல்லிய குரலில்",
            }],
        }] * 5,
    }
    with patch(
        "modules.director.openai_responses_provider.urlopen",
        return_value=FakeResponse(response_for(data)),
    ):
        screenplay = make_provider(tmp_path).generate_screenplay(
            pitch, continuity_context="மாலதி நீலச் சால்வை அணிவார்."
        )

    assert len(screenplay.scenes) == 5
    assert screenplay.language == "ta"
    assert screenplay.scenes[0].dialogue[0].character == "மாலதி"
    assert screenplay.next_week_teaser.startswith("அடுத்த வாரம்")


def test_openai_screenplay_prompt_respects_non_horror_genres(tmp_path):
    pitch = EpisodePitch(
        title="மழைக்குப் பின்", genre="romance", logline="இரு மனங்கள் சந்திக்கின்றன",
        premise="மழை பெய்யும் நாட்களில் சந்திக்கும் இருவர் பழைய தவறான புரிதலைத் தீர்க்கிறார்கள்.",
        characters=[CharacterBlueprint("யாழினி", "lead", "மஞ்சள் சுடிதார் அணிந்த புகைப்படக் கலைஞர்")],
    )
    data = {
        "hook": "ஒவ்வொரு மழையிலும் அவள் அதே மனிதரைச் சந்திக்கிறாள்.",
        "ending": "இருவரும் உண்மையைப் பகிர்ந்து புதிய தொடக்கத்தைத் தேர்ந்தெடுக்கிறார்கள்.",
        "next_week_teaser": "அவர்களின் முதல் பயணம் ஒரு புதிய ரகசியத்தை வெளிப்படுத்துகிறது.",
        "scenes": [{
            "heading": "வெளி. பேருந்து நிறுத்தம் - மாலை",
            "visual_action": "யாழினி மழையிலிருந்து ஒதுங்கி நிற்கிறாள்.",
            "emotional_beat": "தயக்கத்துடன் கூடிய ஈர்ப்பு.",
            "camera_direction": "மென்மையான tracking shot.",
            "sound_cues": ["மழைத்துளிகள்"],
            "dialogue": [{"character": "யாழினி", "text": "நீங்களும் இங்கேயா?", "delivery": "சிரித்தபடி"}],
        }] * 5,
    }
    with patch(
        "modules.director.openai_responses_provider.urlopen",
        return_value=FakeResponse(response_for(data)),
    ) as mocked:
        make_provider(tmp_path).generate_screenplay(pitch)

    payload = json.loads(mocked.call_args.args[0].data.decode("utf-8"))
    instructions = payload["input"][0]["content"]
    assert "genre-aware" in instructions
    assert "Build chemistry" in instructions
    assert "earned scares" not in instructions
    assert "do not inject horror" in instructions


def test_openai_responses_provider_rejects_incomplete_response(tmp_path):
    with patch(
        "modules.director.openai_responses_provider.urlopen",
        return_value=FakeResponse({"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}}),
    ):
        with pytest.raises(RuntimeError, match="did not complete"):
            make_provider(tmp_path).generate_pitch(
                "horror", avoid_titles=set(), existing_character_names=set()
            )


def test_openai_responses_provider_requires_api_key(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        OpenAIResponsesCreativeProvider(
            model="gpt-6.2-sol",
            usage_budget=UsageBudget(tmp_path / "usage.sqlite3"),
        )


def test_openai_responses_provider_rejects_non_https_endpoint(tmp_path):
    with pytest.raises(ValueError, match="HTTPS"):
        OpenAIResponsesCreativeProvider(
            api_key="test-key", model="gpt-6.2-sol", base_url="http://example.test/v1",
            usage_budget=UsageBudget(tmp_path / "usage.sqlite3"),
        )


def test_openai_responses_provider_blocks_paid_calls_without_explicit_opt_in(tmp_path):
    provider = make_provider(tmp_path, allow_paid_usage=False)
    with patch("modules.director.openai_responses_provider.urlopen") as mocked:
        with pytest.raises(RuntimeError, match="paid usage is disabled"):
            provider.generate_pitch("horror", avoid_titles=set(), existing_character_names=set())
    mocked.assert_not_called()
    assert provider.usage_budget.month_to_date_usd() == 0


def test_openai_responses_provider_blocks_unknown_unpriced_model_before_network(tmp_path):
    provider = OpenAIResponsesCreativeProvider(
        api_key="test-key", model="unverified-model", allow_paid_usage=True,
        usage_budget=UsageBudget(tmp_path / "usage.sqlite3"),
    )
    with patch("modules.director.openai_responses_provider.urlopen") as mocked:
        with pytest.raises(ValueError, match="No verified standard pricing"):
            provider.generate_pitch("horror", avoid_titles=set(), existing_character_names=set())
    mocked.assert_not_called()


def test_usage_budget_blocks_requests_that_would_cross_monthly_cap(tmp_path):
    budget = UsageBudget(tmp_path / "usage.sqlite3", monthly_budget_usd=0.01)
    budget.record_usage("gpt-6.2-sol", 1000, 500)
    with pytest.raises(RuntimeError, match="budget guard blocked"):
        budget.ensure_within_budget("gpt-6.2-sol", 1000, 12000)


def test_usage_budget_refuses_unknown_models(tmp_path):
    with pytest.raises(ValueError, match="No verified standard pricing"):
        UsageBudget(tmp_path / "usage.sqlite3").ensure_within_budget("unknown", 100, 100)


def test_usage_budget_atomically_holds_reservations_until_settled(tmp_path):
    budget = UsageBudget(tmp_path / "reserved.sqlite3", monthly_budget_usd=0.01)
    first = budget.reserve_request("gpt-6.2-sol", 1000, 500)
    assert budget.reserved_usd() > 0
    with pytest.raises(RuntimeError, match="budget guard blocked"):
        budget.reserve_request("gpt-6.2-sol", 1000, 500)

    budget.settle_reservation(first, "gpt-6.2-sol", 10, 10)
    assert budget.reserved_usd() == 0
    assert budget.month_to_date_usd() > 0
    second = budget.reserve_request("gpt-6.2-sol", 1000, 500)
    assert second > first


def test_ambiguous_openai_network_failure_keeps_budget_reservation(tmp_path):
    from urllib.error import URLError

    provider = make_provider(tmp_path)
    with patch(
        "modules.director.openai_responses_provider.urlopen",
        side_effect=URLError("connection interrupted"),
    ):
        with pytest.raises(RuntimeError, match="Could not get a valid response"):
            provider.generate_pitch("horror", avoid_titles=set(), existing_character_names=set())
    assert provider.usage_budget.reserved_usd() > 0
