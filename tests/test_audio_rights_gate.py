import json
from pathlib import Path

import pytest

from modules.audio_engine import audio_mixer


def _asset(path: Path, media_type: str) -> dict:
    return {
        "path": str(path),
        "media_type": media_type,
        "rights_basis": "original",
        "creator": "Test production team",
        "creation_method": "Created specifically for this test fixture",
    }


def _profile(tmp_path: Path, *, include_rights: bool) -> Path:
    narration = tmp_path / "narration.wav"
    music = tmp_path / "music.wav"
    effect = tmp_path / "effect.wav"
    for path in (narration, music, effect):
        path.write_bytes(b"test audio input")

    profile = {
        "narration": str(narration),
        "music": str(music),
        "sound_effects": [
            {"file": str(effect), "start": 1, "duration": 1}
        ],
        "output": str(tmp_path / "mixed.mp3"),
    }
    if include_rights:
        profile["assets"] = [
            _asset(narration, "audio"),
            _asset(music, "audio"),
            _asset(effect, "audio"),
        ]

    profile_path = tmp_path / "profile.json"
    profile_path.write_text(json.dumps(profile), encoding="utf-8")
    return profile_path


def test_audio_mixer_blocks_all_stems_without_rights_metadata(
    tmp_path, monkeypatch
):
    profile_path = _profile(tmp_path, include_rights=False)
    invoked = False

    def unexpected_ffmpeg(_command):
        nonlocal invoked
        invoked = True

    monkeypatch.setattr(audio_mixer, "run_command", unexpected_ffmpeg)

    with pytest.raises(ValueError, match="rights metadata missing"):
        audio_mixer.build_audio(profile_path)

    assert invoked is False


def test_audio_mixer_accepts_rights_for_narration_music_and_effects(
    tmp_path, monkeypatch
):
    profile_path = _profile(tmp_path, include_rights=True)

    def fake_ffmpeg(command):
        Path(command[-1]).write_bytes(b"rendered audio")

    monkeypatch.setattr(audio_mixer, "run_command", fake_ffmpeg)

    output = audio_mixer.build_audio(profile_path)

    assert output.is_file()
    assert output.read_bytes() == b"rendered audio"
