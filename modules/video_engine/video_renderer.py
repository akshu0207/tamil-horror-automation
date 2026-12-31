"""Render a vertical horror video from still scenes and a finished audio track.

The renderer deliberately keeps image generation separate: scenes are supplied as
licensed/local image files in a JSON manifest, then FFmpeg assembles them into a
1080x1920 MP4 and synchronizes the soundtrack.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from modules.director.rights_gate import validate_production_assets

ROOT = Path(__file__).resolve().parents[2]


def resolve_path(value: str | Path, *, base: Path = ROOT) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else base / path


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode:
        raise RuntimeError(result.stderr[-4000:] or "FFmpeg command failed.")
    return result


def probe_duration(media_path: Path, *, ffprobe: str = "ffprobe") -> float:
    """Return media duration in seconds using ffprobe."""
    if not shutil.which(ffprobe):
        raise RuntimeError("ffprobe was not found. Install FFmpeg and add it to PATH.")
    result = _run([
        ffprobe,
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ])
    try:
        duration = float(result.stdout.strip())
    except ValueError as exc:
        raise RuntimeError(f"Could not read media duration: {media_path}") from exc
    if duration <= 0:
        raise ValueError(f"Media duration must be positive: {media_path}")
    return duration


def fit_scene_durations(scenes: list[dict[str, Any]], audio_duration: float) -> list[dict[str, Any]]:
    """Extend the final still when needed so the visuals cover the full audio."""
    if audio_duration <= 0:
        raise ValueError("Audio duration must be positive.")
    fitted = [dict(scene) for scene in scenes]
    total = sum(float(scene["duration"]) for scene in fitted)
    if total < audio_duration:
        fitted[-1]["duration"] = float(fitted[-1]["duration"]) + (audio_duration - total)
    return fitted


def _escape_subtitle_path(path: Path) -> str:
    """Escape a path for FFmpeg's subtitles filter argument."""
    value = path.resolve().as_posix()
    value = value.replace("'", r"\'").replace(":", r"\:").replace(",", r"\,")
    return value


def load_manifest(manifest_path: str | Path) -> dict[str, Any]:
    path = resolve_path(manifest_path)
    with path.open("r", encoding="utf-8-sig") as handle:
        manifest = json.load(handle)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("scenes"), list):
        raise ValueError("Scene manifest must be an object containing a scenes list.")
    if not manifest["scenes"]:
        raise ValueError("Scene manifest must contain at least one scene.")
    return manifest


def build_render_command(
    *,
    scenes: list[dict[str, Any]],
    audio_path: Path,
    output_path: Path,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    subtitle_path: Path | None = None,
    ffmpeg: str = "ffmpeg",
) -> list[str]:
    """Build a deterministic FFmpeg command; exposed separately for testing."""
    if width <= 0 or height <= 0 or fps <= 0:
        raise ValueError("Video width, height and fps must be positive integers.")
    if not scenes:
        raise ValueError("At least one scene is required.")

    command = [ffmpeg, "-y"]
    for scene in scenes:
        duration = float(scene["duration"])
        command.extend([
            "-loop", "1",
            "-framerate", str(fps),
            "-t", f"{duration:.3f}",
            "-i", str(scene["resolved_image"]),
        ])

    audio_index = len(scenes)
    command.extend(["-i", str(audio_path)])

    filters: list[str] = []
    video_labels: list[str] = []
    for index in range(len(scenes)):
        label = f"scene{index}"
        video_labels.append(f"[{label}]")
        filters.append(
            f"[{index}:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,fps={fps},format=yuv420p[{label}]"
        )

    filters.append(
        "".join(video_labels) + f"concat=n={len(scenes)}:v=1:a=0[video]"
    )
    video_output = "[video]"
    if subtitle_path:
        filters.append(
            f"[video]subtitles=filename='{_escape_subtitle_path(subtitle_path)}'"
            "[captioned]"
        )
        video_output = "[captioned]"

    command.extend([
        "-filter_complex", ";".join(filters),
        "-map", video_output,
        "-map", f"{audio_index}:a:0",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-r", str(fps),
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        str(output_path),
    ])
    return command


def render_video(
    manifest_path: str | Path,
    audio_path: str | Path,
    output_path: str | Path,
    *,
    subtitle_path: str | Path | None = None,
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
) -> Path:
    """Render a vertical MP4 using the scene manifest and an audio master."""
    if not shutil.which(ffmpeg):
        raise RuntimeError("ffmpeg was not found. Install FFmpeg and add it to PATH.")

    manifest_file = resolve_path(manifest_path)
    manifest = load_manifest(manifest_file)
    base = manifest_file.parent

    audio = resolve_path(audio_path)
    if not audio.is_file():
        raise FileNotFoundError(f"Audio track not found: {audio}")

    settings = manifest.get("video", {})
    width = int(settings.get("width", 1080))
    height = int(settings.get("height", 1920))
    fps = int(settings.get("fps", 30))

    scenes: list[dict[str, Any]] = []
    for number, raw_scene in enumerate(manifest["scenes"], start=1):
        if not isinstance(raw_scene, dict) or not raw_scene.get("image"):
            raise ValueError(f"Scene {number} must contain an image path.")
        try:
            duration = float(raw_scene.get("duration", 0))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Scene {number} has an invalid duration.") from exc
        if duration <= 0:
            raise ValueError(f"Scene {number} duration must be greater than zero.")
        image_path = resolve_path(raw_scene["image"], base=base)
        if not image_path.is_file():
            raise FileNotFoundError(f"Scene {number} image not found: {image_path}")
        scenes.append({"resolved_image": image_path, "duration": duration})

    required_assets = [scene["resolved_image"] for scene in scenes]
    required_assets.append(audio)
    validate_production_assets(
        manifest.get("assets"),
        required_assets,
        base=manifest_file.parent,
    )

    output = resolve_path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    subtitles = resolve_path(subtitle_path) if subtitle_path else None
    if subtitles and not subtitles.is_file():
        raise FileNotFoundError(f"Subtitle file not found: {subtitles}")

    audio_duration = probe_duration(audio, ffprobe=ffprobe)
    scenes = fit_scene_durations(scenes, audio_duration)

    command = build_render_command(
        scenes=scenes,
        audio_path=audio,
        output_path=output,
        width=width,
        height=height,
        fps=fps,
        subtitle_path=subtitles,
        ffmpeg=ffmpeg,
    )
    _run(command)
    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError("Video render did not produce a non-empty MP4.")
    return output



def build_clip_render_command(
    *,
    clips: list[dict[str, Any]],
    audio_path: Path,
    output_path: Path,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    subtitle_path: Path | None = None,
    ffmpeg: str = "ffmpeg",
    tail_pad_seconds: float = 0.0,
) -> list[str]:
    """Build a vertical MP4 render command from imported Kling video clips."""
    if width <= 0 or height <= 0 or fps <= 0:
        raise ValueError("Video width, height and fps must be positive integers.")
    if not clips:
        raise ValueError("At least one imported video clip is required.")
    if tail_pad_seconds < 0:
        raise ValueError("tail_pad_seconds cannot be negative.")

    command = [ffmpeg, "-y"]
    for clip in clips:
        command.extend(["-i", str(clip["resolved_path"])])
    audio_index = len(clips)
    command.extend(["-i", str(audio_path)])

    filters: list[str] = []
    labels: list[str] = []
    for index, clip in enumerate(clips):
        duration = float(clip["duration"])
        if duration <= 0:
            raise ValueError(f"Clip {index + 1} duration must be positive.")
        label = f"clip{index}"
        labels.append(f"[{label}]")
        chain = (
            f"[{index}:v]trim=duration={duration:.3f},setpts=PTS-STARTPTS,"
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,fps={fps},format=yuv420p"
        )
        if index == len(clips) - 1 and tail_pad_seconds > 0:
            chain += f",tpad=stop_mode=clone:stop_duration={tail_pad_seconds:.3f}"
        filters.append(chain + f"[{label}]")
    filters.append("".join(labels) + f"concat=n={len(clips)}:v=1:a=0[video]")

    video_output = "[video]"
    if subtitle_path:
        filters.append(
            f"[video]subtitles=filename='{_escape_subtitle_path(subtitle_path)}'[captioned]"
        )
        video_output = "[captioned]"
    command.extend([
        "-filter_complex", ";".join(filters),
        "-map", video_output,
        "-map", f"{audio_index}:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", str(fps),
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart", str(output_path),
    ])
    return command


def render_kling_clips(
    manifest_path: str | Path,
    audio_path: str | Path,
    output_path: str | Path,
    *,
    subtitle_path: str | Path | None = None,
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
) -> Path:
    """Assemble imported Kling clips with a finished audio master and optional SRT."""
    if not shutil.which(ffmpeg):
        raise RuntimeError("ffmpeg was not found. Install FFmpeg and add it to PATH.")
    manifest_file = resolve_path(manifest_path)
    with manifest_file.open("r", encoding="utf-8-sig") as handle:
        manifest = json.load(handle)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("clips"), list):
        raise ValueError("Clip manifest must contain a clips array.")
    if not manifest.get("ready_for_assembly"):
        raise ValueError("Clip manifest is incomplete; import every unique shot before rendering.")
    if not manifest["clips"]:
        raise ValueError("Clip manifest contains no video clips.")

    base = manifest_file.parent
    clips: list[dict[str, Any]] = []
    for index, item in enumerate(manifest["clips"], start=1):
        if not isinstance(item, dict) or not item.get("path"):
            raise ValueError(f"Clip entry {index} is missing its path.")
        path = resolve_path(item["path"], base=base)
        if not path.is_file() or path.stat().st_size == 0:
            raise FileNotFoundError(f"Imported Kling clip is missing or empty: {path}")
        duration = float(item.get("duration_seconds", 0))
        if duration <= 0:
            raise ValueError(f"Clip entry {index} has an invalid duration.")
        clips.append({"resolved_path": path, "duration": duration})

    audio = resolve_path(audio_path)
    if not audio.is_file():
        raise FileNotFoundError(f"Audio track not found: {audio}")
    required_assets = [item["resolved_path"] for item in clips] + [audio]
    validate_production_assets(
        manifest.get("assets"), required_assets, base=manifest_file.parent
    )

    settings = manifest.get("video", {})
    width, height, fps = (
        int(settings.get("width", 1080)),
        int(settings.get("height", 1920)),
        int(settings.get("fps", 30)),
    )
    subtitles = resolve_path(subtitle_path) if subtitle_path else None
    if subtitles and not subtitles.is_file():
        raise FileNotFoundError(f"Subtitle file not found: {subtitles}")
    audio_duration = probe_duration(audio, ffprobe=ffprobe)
    planned_duration = sum(item["duration"] for item in clips)
    tail_pad = max(0.0, audio_duration - planned_duration)
    output = resolve_path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    command = build_clip_render_command(
        clips=clips, audio_path=audio, output_path=output,
        width=width, height=height, fps=fps, subtitle_path=subtitles,
        ffmpeg=ffmpeg, tail_pad_seconds=tail_pad,
    )
    _run(command)
    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError("Kling clip assembly did not produce a non-empty MP4.")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="Render a vertical Tamil horror MP4.")
    parser.add_argument("--manifest", required=True, help="JSON scene manifest")
    parser.add_argument("--audio", required=True, help="Finished narration/audio mix")
    parser.add_argument("--output", default="output/videos/horror_short.mp4")
    parser.add_argument("--subtitles", help="Optional SRT subtitle file")
    args = parser.parse_args()
    result = render_video(
        args.manifest,
        args.audio,
        args.output,
        subtitle_path=args.subtitles,
    )
    print(f"VIDEO RENDERED: {result}")


if __name__ == "__main__":
    main()
