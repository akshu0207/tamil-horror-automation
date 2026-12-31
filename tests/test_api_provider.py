import json
from unittest.mock import patch

import pytest

from modules.director.api_provider import OpenAICompatibleProvider
from modules.director.models import CharacterBlueprint, EpisodePitch


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload, ensure_ascii=False).encode("utf-8")


def api_response(data):
    return {"choices": [{"message": {"content": json.dumps(data, ensure_ascii=False)}}]}


def provider():
    return OpenAICompatibleProvider(
        base_url="https://example.test/v1", api_key="test-secret", model="test-model"
    )


def test_api_provider_creates_tamil_pitch():
    data = {
        "title": "மழையின் நினைவு",
        "logline": "ஒரு மழை ஒரு குடும்பத்தின் மறந்த உண்மையைத் திறக்கிறது.",
        "premise": "ஒரு இளம் பெண் பழைய வீட்டில் ஒவ்வொரு மழைக்கும் ஒலிக்கும் குரலைத் தேடுகிறாள்.",
        "characters": [{
            "name": "யாழினி", "role": "protagonist",
            "visual_identity": "பச்சைத் துப்பட்டா அணிந்த புகைப்படக் கலைஞர்",
            "personality": ["கவனமான", "தைரியமான"],
        }],
    }
    with patch("modules.director.api_provider.urlopen", return_value=FakeResponse(api_response(data))):
        pitch = provider().generate_pitch(
            "mystery", avoid_titles=set(), existing_character_names=set()
        )
    assert pitch.title == "மழையின் நினைவு"
    assert pitch.characters[0].name == "யாழினி"


def test_api_provider_expands_pitch_and_preserves_character_identity():
    pitch = EpisodePitch(
        title="Test", genre="drama", logline="A logline", premise="A premise",
        characters=[CharacterBlueprint("Anu", "lead", "Yellow raincoat")],
    )
    data = {
        "hook": "A strange letter arrives.",
        "ending": "She chooses to tell the truth.",
        "next_week_teaser": "The next letter has her name.",
        "scenes": [{
            "heading": "INT. HOME - NIGHT", "visual_action": "Anu opens the letter.",
            "emotional_beat": "Unease becomes resolve.",
            "camera_direction": "Slow push-in.", "sound_cues": ["Rain"],
            "dialogue": [{"character": "Anu", "text": "Who sent this?", "delivery": "quiet"}],
        }],
    }
    with patch("modules.director.api_provider.urlopen", return_value=FakeResponse(api_response(data))):
        screenplay = provider().generate_screenplay(pitch)
    assert screenplay.episode_id == pitch.episode_id
    assert screenplay.scenes[0].dialogue[0].character == "Anu"
    assert screenplay.next_week_teaser == "The next letter has her name."


def test_api_provider_rejects_unknown_screenplay_character():
    pitch = EpisodePitch(
        title="Test", genre="drama", logline="A logline", premise="A premise",
        characters=[CharacterBlueprint("Anu", "lead", "Yellow raincoat")],
    )
    data = {
        "hook": "Hook", "ending": "Ending",
        "scenes": [{
            "heading": "INT. HOME - NIGHT", "visual_action": "A door opens.",
            "emotional_beat": "Fear", "camera_direction": "Close-up",
            "dialogue": [{"character": "Unknown", "text": "Hello"}],
        }],
    }
    with patch("modules.director.api_provider.urlopen", return_value=FakeResponse(api_response(data))):
        with pytest.raises(RuntimeError, match="unknown characters"):
            provider().generate_screenplay(pitch)


def test_api_provider_requires_endpoint_and_model(monkeypatch):
    monkeypatch.delenv("DIRECTOR_API_BASE_URL", raising=False)
    monkeypatch.delenv("DIRECTOR_MODEL", raising=False)
    with pytest.raises(ValueError, match="DIRECTOR_API_BASE_URL"):
        OpenAICompatibleProvider()
