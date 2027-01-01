import json
from unittest.mock import patch

import pytest

from modules.director.models import CharacterBlueprint, EpisodePitch
from modules.director.openai_responses_provider import OpenAIResponsesCreativeProvider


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
        "output": [{
            "type": "message",
            "content": [{"type": "output_text", "text": json.dumps(data, ensure_ascii=False)}],
        }],
    }


def make_provider():
    return OpenAIResponsesCreativeProvider(
        api_key="test-key", model="test-model", base_url="https://example.test/v1"
    )


def test_openai_responses_provider_generates_tamil_pitch_and_uses_structured_outputs():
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
    with patch(
        "modules.director.openai_responses_provider.urlopen",
        return_value=FakeResponse(response_for(data)),
    ) as mocked:
        pitch = make_provider().generate_pitch(
            "horror", avoid_titles=set(), existing_character_names=set()
        )

    request = mocked.call_args.args[0]
    payload = json.loads(request.data.decode("utf-8"))
    assert request.full_url == "https://example.test/v1/responses"
    assert payload["text"]["format"]["type"] == "json_schema"
    assert payload["text"]["format"]["strict"] is True
    assert payload["store"] is False
    assert pitch.title == "நிழலின் மறுபக்கம்"
    assert pitch.language == "ta"
    assert pitch.characters[0].name == "மாலதி"


def test_openai_responses_provider_generates_screenplay_and_checks_character_names():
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
        screenplay = make_provider().generate_screenplay(pitch, continuity_context="மாலதி நீலச் சால்வை அணிவார்.")

    assert len(screenplay.scenes) == 5
    assert screenplay.language == "ta"
    assert screenplay.scenes[0].dialogue[0].character == "மாலதி"
    assert screenplay.next_week_teaser.startswith("அடுத்த வாரம்")


def test_openai_responses_provider_rejects_incomplete_response():
    with patch(
        "modules.director.openai_responses_provider.urlopen",
        return_value=FakeResponse({"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}}),
    ):
        with pytest.raises(RuntimeError, match="did not complete"):
            make_provider().generate_pitch(
                "horror", avoid_titles=set(), existing_character_names=set()
            )


def test_openai_responses_provider_requires_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        OpenAIResponsesCreativeProvider(model="test-model")


def test_openai_responses_provider_rejects_non_https_endpoint():
    with pytest.raises(ValueError, match="HTTPS"):
        OpenAIResponsesCreativeProvider(
            api_key="test-key", model="test-model", base_url="http://example.test/v1"
        )
