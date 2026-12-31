"""Media handoff, timed subtitles and render-quality checks for production runs."""
from __future__ import annotations
import json
import subprocess
from pathlib import Path
from typing import Any

def build_media_plan(blueprint: dict[str, Any], asset_paths: dict[str, str], *, output_directory: str = "output/media", voice_by_character: dict[str, str] | None = None) -> dict[str, Any]:
    if not isinstance(blueprint, dict) or not blueprint.get("episode_id"):
        raise ValueError("A production blueprint with an episode_id is required.")
    scenes = blueprint.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("Blueprint must contain at least one scene.")
    voices, root = voice_by_character or {}, Path(output_directory)
    shot_tasks, dialogue_tasks, sound_tasks, missing = [], [], [], []
    for scene in scenes:
        number = int(scene["scene_number"])
        for shot in scene.get("shots", []):
            keys = list(shot.get("visual_asset_keys", []))
            resolved = [{"asset_key": key, "path": asset_paths[key]} for key in keys if asset_paths.get(key)]
            missing.extend(key for key in keys if not asset_paths.get(key))
            shot_tasks.append({"scene_number": number, "shot_number": int(shot["shot_number"]),
                "duration_seconds": float(shot["duration_seconds"]), "framing": shot["framing"],
                "camera_movement": shot["camera_movement"], "visual_assets": resolved,
                "status": "blocked_missing_asset" if len(resolved) != len(keys) else "ready_for_asset_review"})
        for cue in scene.get("dialogue", []):
            seq, speaker = int(cue["sequence"]), str(cue["character"])
            dialogue_tasks.append({"scene_number": number, "sequence": seq, "character": speaker,
                "text": cue["text"], "delivery": cue["delivery"], "voice": voices.get(speaker),
                "output_path": str(root / "voice" / f"scene-{number:03d}-line-{seq:03d}.mp3"),
                "status": "voice_not_configured" if speaker not in voices else "awaiting_voice_generation"})
        for idx, cue in enumerate(scene.get("sound_cues", []), 1):
            sound_tasks.append({"scene_number": number, "sequence": idx, "description": cue,
                "status": "awaiting_original_or_cleared_sound_asset"})
    return {"schema_version": 1, "episode_id": blueprint["episode_id"],
        "blueprint_id": blueprint.get("blueprint_id"), "output_directory": str(root),
        "video": {"width": 1080, "height": 1920, "fps": 30, "container": "mp4"},
        "shot_tasks": shot_tasks, "dialogue_tasks": dialogue_tasks, "sound_tasks": sound_tasks,
        "missing_asset_keys": sorted(set(missing)), "ready_for_render": bool(shot_tasks) and not missing,
        "render_blockers": (["Missing required visual asset mappings."] if missing else []) + ["Audio master and explicit subtitle timings are still required."],
        "rights_note": "Asset path mapping is not rights clearance; existing fail-closed rights checks remain mandatory."}

def write_srt(cues: list[dict[str, Any]], output_path: str | Path) -> Path:
    if not isinstance(cues, list) or not cues:
        raise ValueError("At least one explicitly timed subtitle cue is required.")
    def stamp(seconds: float) -> str:
        millis = round(seconds * 1000); hours, rem = divmod(millis, 3600000)
        minutes, rem = divmod(rem, 60000); whole, ms = divmod(rem, 1000)
        return f"{hours:02d}:{minutes:02d}:{whole:02d},{ms:03d}"
    blocks, previous_end = [], -1.0
    for index, cue in enumerate(cues, 1):
        try: start, end = float(cue["start"]), float(cue["end"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Every subtitle cue needs numeric start and end timings.") from exc
        caption = str(cue.get("text", "")).strip()
        if start < 0 or end <= start or not caption:
            raise ValueError(f"Subtitle cue {index} has invalid timing or empty text.")
        if start < previous_end: raise ValueError("Subtitle cues must be ordered and cannot overlap.")
        previous_end = end; speaker = str(cue.get("speaker", "")).strip()
        blocks.append(f"{index}\n{stamp(start)} --> {stamp(end)}\n{speaker + ': ' if speaker else ''}{caption}")
    target = Path(output_path); target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n\n".join(blocks) + "\n", encoding="utf-8-sig")
    return target

def inspect_render(video_path: str | Path, *, ffprobe: str = "ffprobe", expected_width: int = 1080, expected_height: int = 1920, minimum_duration: float = 1.0) -> dict[str, Any]:
    path = Path(video_path).expanduser()
    if not path.is_file() or path.stat().st_size == 0: raise FileNotFoundError(f"Rendered video is missing or empty: {path}")
    command = [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode: raise RuntimeError(result.stderr[-3000:] or "ffprobe could not inspect the rendered file.")
    try: metadata = json.loads(result.stdout)
    except json.JSONDecodeError as exc: raise RuntimeError("ffprobe returned invalid JSON metadata.") from exc
    streams = metadata.get("streams", [])
    video = next((item for item in streams if item.get("codec_type") == "video"), None)
    audio = next((item for item in streams if item.get("codec_type") == "audio"), None)
    duration = float(metadata.get("format", {}).get("duration", 0) or 0); issues = []
    if video is None: issues.append("No video stream found.")
    else:
        width, height = int(video.get("width", 0)), int(video.get("height", 0))
        if (width, height) != (expected_width, expected_height): issues.append(f"Expected {expected_width}x{expected_height}; found {width}x{height}.")
        if width >= height: issues.append("Video is not portrait.")
    if audio is None: issues.append("No audio stream found.")
    if duration < minimum_duration: issues.append(f"Duration {duration:.2f}s is below the {minimum_duration:.2f}s minimum.")
    return {"path": str(path), "file_size_bytes": path.stat().st_size, "duration_seconds": duration,
        "video_codec": video.get("codec_name") if video else None, "audio_codec": audio.get("codec_name") if audio else None,
        "width": int(video.get("width", 0)) if video else None, "height": int(video.get("height", 0)) if video else None,
        "passed": not issues, "issues": issues,
        "limitations": ["Technical inspection cannot judge story quality, visual continuity, Tamil pronunciation, mix balance, or rights clearance.", "A human must review the exported video and audio before release."]}

def save_media_plan(plan: dict[str, Any], output_path: str | Path) -> Path:
    target = Path(output_path); target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target
