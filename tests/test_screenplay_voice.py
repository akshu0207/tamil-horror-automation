import json
import sys
from pathlib import Path
from types import SimpleNamespace

from modules.director.screenplay import DialogueLine, Screenplay, ScreenplayScene
from modules.voice_engine.screenplay_voice import generate_screenplay_audio


class FakeCommunicate:
    voices = []

    def __init__(self, *, text, voice, rate, pitch):
        self.text = text
        self.voice = voice
        self.__class__.voices.append((text, voice))

    async def save(self, path):
        Path(path).write_bytes(b"voice-segment")


def make_screenplay():
    return Screenplay(
        episode_id="voice-test-episode", title="இரவு அழைப்பு",
        genre="horror", language="ta",
        hook="அந்த இரவில் அவளுக்கு வந்த அழைப்பு சாதாரணமானது இல்லை.",
        scenes=[
            ScreenplayScene(
                1, "உள். வீடு - இரவு", "கதவு மெதுவாகத் திறக்கிறது.",
                "அமைதி பயமாக மாறுகிறது.", "மெதுவான நெருக்கக் காட்சி.",
                dialogue=[
                    DialogueLine("ஆதிரை", "யார் பேசுறது?", "கிசுகிசுப்பு"),
                    DialogueLine("மாலா", "பின்னாடி திரும்பாதே!", "அவசரம்"),
                ],
            )
        ],
        ending="அழைப்பு துண்டிக்கப்பட்ட பிறகும் அந்தக் குரல் அறைக்குள் கேட்டது.",
    )


def test_screenplay_voice_creates_audio_srt_and_voice_manifest(tmp_path, monkeypatch):
    import modules.voice_engine.screenplay_voice as voice_module

    FakeCommunicate.voices = []
    monkeypatch.setitem(sys.modules, "edge_tts", SimpleNamespace(Communicate=FakeCommunicate))
    monkeypatch.setattr(voice_module.shutil, "which", lambda _: "available")

    def fake_run(command, **kwargs):
        if command[0] == "ffprobe":
            return SimpleNamespace(returncode=0, stdout="1.25", stderr="")
        Path(command[-1]).write_bytes(b"generated-audio")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(voice_module.subprocess, "run", fake_run)
    result = __import__("asyncio").run(generate_screenplay_audio(
        make_screenplay(), tmp_path / "audio",
        voice_by_character={"மாலா": "ta-IN-ValluvarNeural"},
        pause_seconds=0.3,
    ))

    assert result["segment_count"] == 4
    assert result["audio_path"].is_file()
    assert result["subtitle_path"].is_file()
    assert result["manifest_path"].is_file()
    assert ("பின்னாடி திரும்பாதே!", "ta-IN-ValluvarNeural") in FakeCommunicate.voices
    captions = result["subtitle_path"].read_text(encoding="utf-8-sig")
    assert "யார் பேசுறது?" in captions
    manifest = json.loads(result["manifest_path"].read_text(encoding="utf-8"))
    assert manifest["duration_seconds"] == 5.9
    assert manifest["voice_provider"] == "edge-tts"
    assert len(manifest["scene_audio"]) == 1
    assert Path(manifest["scene_audio"][0]["audio_path"]).is_file()
    assert Path(manifest["scene_audio"][0]["subtitle_path"]).is_file()


def test_screenplay_voice_rejects_negative_pause(tmp_path):
    import pytest
    import asyncio

    with pytest.raises(ValueError, match="pause_seconds"):
        asyncio.run(generate_screenplay_audio(
            make_screenplay(), tmp_path, pause_seconds=-0.1
        ))
