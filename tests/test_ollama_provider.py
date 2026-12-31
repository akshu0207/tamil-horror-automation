import json
from unittest.mock import patch

import pytest

from modules.director.ollama_provider import OllamaCreativeProvider


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload, ensure_ascii=False).encode("utf-8")


def test_ollama_provider_builds_tamil_episode_pitch():
    model_content = {
        "title": "நிலா மறந்த இரவு",
        "logline": "ஒரு நகரம் ஒரு இரவை மறந்துவிடுகிறது.",
        "premise": "ஒரு பேருந்து ஓட்டுநர் மட்டும் அந்த இரவை நினைவில் வைத்திருக்கிறார்.",
        "characters": [{
            "name": "தேவி",
            "role": "protagonist",
            "visual_identity": "மழையில் நனைந்த நீலச் சட்டை அணிந்த பேருந்து ஓட்டுநர்",
            "personality": ["தைரியம்", "கவனம்"],
            "voice_notes": "இயல்பான பேச்சுத் தமிழ்",
            "backstory": "அவர் அந்த நகரத்தில் பிறந்து வளர்ந்தவர்.",
        }],
    }
    response = {"message": {"content": json.dumps(model_content, ensure_ascii=False)}}
    provider = OllamaCreativeProvider(model="test-model")

    with patch("modules.director.ollama_provider.urlopen", return_value=FakeResponse(response)):
        pitch = provider.generate_pitch(
            "mystery", avoid_titles=set(), existing_character_names=set()
        )

    assert pitch.title == "நிலா மறந்த இரவு"
    assert pitch.genre == "mystery"
    assert pitch.language == "ta"
    assert pitch.characters[0].name == "தேவி"


def test_ollama_provider_rejects_reused_title():
    response = {"message": {"content": json.dumps({
        "title": "Old title",
        "logline": "A logline",
        "premise": "A premise",
        "characters": [{
            "name": "New character",
            "role": "lead",
            "visual_identity": "Red coat",
        }],
    })}}
    provider = OllamaCreativeProvider()

    with patch("modules.director.ollama_provider.urlopen", return_value=FakeResponse(response)):
        with pytest.raises(RuntimeError, match="repeated"):
            provider.generate_pitch(
                "horror", avoid_titles={"old title"}, existing_character_names=set()
            )


def test_ollama_provider_rejects_invalid_model_schema():
    response = {"message": {"content": '{"title": "Incomplete"}'}}
    provider = OllamaCreativeProvider()

    with patch("modules.director.ollama_provider.urlopen", return_value=FakeResponse(response)):
        with pytest.raises(RuntimeError, match="schema"):
            provider.generate_pitch(
                "drama", avoid_titles=set(), existing_character_names=set()
            )
