"""Generate a timed Tamil voice track and SRT captions from a screenplay.

This uses the existing Edge TTS dependency. Voice selection is configurable per
character; the default is the Tamil female neural voice. No voice is claimed to
be human or guaranteed to pronounce every dialect perfectly.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from modules.director.screenplay import Screenplay
from modules.production_manager.media_pipeline import write_srt

DEFAULT_TAMIL_VOICE = "ta-IN-PallaviNeural"


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if result.returncode:
        raise RuntimeError(result.stderr[-3000:] or "Audio processing command failed.")
    return result


def _probe_duration(path: Path, ffprobe: str) -> float:
    if not shutil.which(ffprobe):
        raise RuntimeError("ffprobe was not found. Install FFmpeg and add it to PATH.")
    result = _run([
        ffprobe, "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path),
    ])
    try:
        duration = float(result.stdout.strip())
    except ValueError as exc:
        raise RuntimeError(f"Could not determine generated voice duration: {path}") from exc
    if duration <= 0:
        raise ValueError(f"Generated voice segment has invalid duration: {path}")
    return duration


def _concat_entry(path: Path) -> str:
    value = path.resolve().as_posix().replace("'", "'\\''")
    return f"file '{value}'"


async def generate_screenplay_audio(
    screenplay: Screenplay,
    output_directory: str | Path = "output/audio",
    *,
    voice_by_character: dict[str, str] | None = None,
    narrator_voice: str = DEFAULT_TAMIL_VOICE,
    default_character_voice: str = DEFAULT_TAMIL_VOICE,
    pause_seconds: float = 0.35,
    rate: str = "-5%",
    pitch: str = "+0Hz",
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
) -> dict[str, Any]:
    """Synthesize hook, character dialogue and ending into one timed audio master."""
    if not screenplay.scenes:
        raise ValueError("Screenplay must contain scenes before voice generation.")
    if pause_seconds < 0:
        raise ValueError("pause_seconds cannot be negative.")
    if not shutil.which(ffmpeg):
        raise RuntimeError("ffmpeg was not found. Install FFmpeg and add it to PATH.")

    try:
        import edge_tts
    except ImportError as exc:
        raise RuntimeError("Install the voice dependency with: pip install -r requirements.txt") from exc

    root = Path(output_directory).expanduser()
    segments_dir = root / "segments"
    segments_dir.mkdir(parents=True, exist_ok=True)
    output_audio = root / f"{screenplay.episode_id}-tamil.mp3"
    subtitle_path = root / f"{screenplay.episode_id}-tamil.srt"
    concat_path = root / f"{screenplay.episode_id}-concat.txt"
    pause_file = root / "pause.mp3"

    script: list[dict[str, str]] = []
    if screenplay.hook.strip():
        script.append({"speaker": "", "text": screenplay.hook.strip(), "voice": narrator_voice, "scene_number": "1"})
    for scene in screenplay.scenes:
        if scene.dialogue:
            for line in scene.dialogue:
                script.append({
                    "speaker": line.character,
                    "text": line.text,
                    "voice": (voice_by_character or {}).get(line.character, default_character_voice),
                    "scene_number": str(scene.number),
                })
        else:
            script.append({
                "speaker": "", "text": scene.visual_action,
                "voice": narrator_voice, "scene_number": str(scene.number),
            })
    if screenplay.ending.strip():
        script.append({"speaker": "", "text": screenplay.ending.strip(), "voice": narrator_voice, "scene_number": str(screenplay.scenes[-1].number)})
    if not script:
        raise ValueError("Screenplay contains no narration or dialogue to synthesize.")

    concat_entries: list[str] = []
    subtitle_cues: list[dict[str, Any]] = []
    manifest_segments: list[dict[str, Any]] = []
    scene_ranges: dict[str, dict[str, float]] = {}
    cursor = 0.0
    for index, item in enumerate(script, start=1):
        target = segments_dir / f"line-{index:03d}.mp3"
        communicator = edge_tts.Communicate(
            text=item["text"], voice=item["voice"], rate=rate, pitch=pitch
        )
        await communicator.save(str(target))
        if not target.is_file() or target.stat().st_size == 0:
            raise RuntimeError(f"Voice generation failed for script line {index}.")
        duration = _probe_duration(target, ffprobe)
        start, end = cursor, cursor + duration
        scene_number = item["scene_number"]
        scene_range = scene_ranges.setdefault(scene_number, {"start": start, "end": end})
        scene_range["start"] = min(scene_range["start"], start)
        scene_range["end"] = max(scene_range["end"], end)
        subtitle_cues.append({
            "start": start, "end": end, "text": item["text"],
            "speaker": item["speaker"], "scene_number": scene_number,
        })
        manifest_segments.append({
            "sequence": index, "scene_number": scene_number,
            "speaker": item["speaker"], "text": item["text"],
            "voice": item["voice"], "path": str(target.resolve()),
            "start": start, "end": end, "duration_seconds": duration,
        })
        concat_entries.append(_concat_entry(target))
        cursor = end
        if index < len(script) and pause_seconds > 0:
            if not pause_file.is_file():
                _run([
                    ffmpeg, "-y", "-f", "lavfi", "-i",
                    "anullsrc=r=24000:cl=mono", "-t", f"{pause_seconds:.3f}",
                    "-c:a", "libmp3lame", "-b:a", "64k", str(pause_file),
                ])
            concat_entries.append(_concat_entry(pause_file))
            cursor += pause_seconds

    concat_path.write_text("\n".join(concat_entries) + "\n", encoding="utf-8")
    _run([
        ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_path),
        "-c:a", "libmp3lame", "-b:a", "192k", str(output_audio),
    ])
    if not output_audio.is_file() or output_audio.stat().st_size == 0:
        raise RuntimeError("Final Tamil voice track was not created.")
    write_srt(subtitle_cues, subtitle_path)
    scene_audio: list[dict[str, Any]] = []
    for scene_number, bounds in sorted(scene_ranges.items(), key=lambda item: int(item[0])):
        scene_start, scene_end = bounds["start"], bounds["end"]
        scene_duration = max(0.01, scene_end - scene_start)
        scene_audio_path = root / f"{screenplay.episode_id}-scene-{int(scene_number):03d}.mp3"
        scene_subtitle_path = root / f"{screenplay.episode_id}-scene-{int(scene_number):03d}.srt"
        _run([
            ffmpeg, "-y", "-ss", f"{scene_start:.3f}", "-i", str(output_audio),
            "-t", f"{scene_duration:.3f}", "-c:a", "libmp3lame", "-b:a", "192k",
            str(scene_audio_path),
        ])
        scene_cues = [{
            "start": cue["start"] - scene_start,
            "end": cue["end"] - scene_start,
            "text": cue["text"], "speaker": cue["speaker"],
        } for cue in subtitle_cues if cue["scene_number"] == scene_number]
        write_srt(scene_cues, scene_subtitle_path)
        scene_audio.append({
            "scene_number": int(scene_number),
            "audio_path": str(scene_audio_path.resolve()),
            "subtitle_path": str(scene_subtitle_path.resolve()),
            "start": scene_start, "end": scene_end,
        })
    manifest = {
        "schema_version": 1,
        "episode_id": screenplay.episode_id,
        "voice_provider": "edge-tts",
        "audio_path": str(output_audio.resolve()),
        "subtitle_path": str(subtitle_path.resolve()),
        "duration_seconds": round(cursor, 3),
        "segments": manifest_segments,
        "scene_audio": scene_audio,
        "limitations": [
            "Voice is neural TTS; review Tamil pronunciation, dialect, emotion and character differentiation in the final video.",
            "Character voices default to one configured Tamil voice unless voice_by_character is supplied.",
            "SRT timings are based on generated audio segment durations, not visual lip-sync.",
        ],
    }
    manifest_path = root / f"{screenplay.episode_id}-voice-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {
        "audio_path": output_audio,
        "subtitle_path": subtitle_path,
        "manifest_path": manifest_path,
        "segment_count": len(script),
        "duration_seconds": manifest["duration_seconds"],
    }


def generate_screenplay_audio_sync(*args: Any, **kwargs: Any) -> dict[str, Any]:
    """Synchronous entry point for CLI and scheduler handlers."""
    return asyncio.run(generate_screenplay_audio(*args, **kwargs))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate Tamil narration, character dialogue audio and timed SRT captions."
    )
    parser.add_argument("--screenplay", required=True, help="Director production JSON artifact or screenplay JSON")
    parser.add_argument("--output", default="output/audio")
    parser.add_argument("--voice-map", help="Optional JSON object mapping character names to Edge TTS voice IDs")
    args = parser.parse_args()
    payload = json.loads(Path(args.screenplay).read_text(encoding="utf-8-sig"))
    screenplay_data = payload.get("run", {}).get("screenplay") or payload.get("screenplay") or payload
    screenplay = Screenplay.from_dict(screenplay_data)
    voice_map = {}
    if args.voice_map:
        voice_map = json.loads(Path(args.voice_map).read_text(encoding="utf-8-sig"))
        if not isinstance(voice_map, dict):
            parser.error("--voice-map must contain a JSON object.")
    result = generate_screenplay_audio_sync(
        screenplay, args.output, voice_by_character=voice_map
    )
    print(f"Tamil audio: {result['audio_path']}")
    print(f"Subtitles: {result['subtitle_path']}")
    print(f"Voice manifest: {result['manifest_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
