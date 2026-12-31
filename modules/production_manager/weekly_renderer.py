"""Render weekday Shorts and the weekend compilation from shared Kling footage."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from modules.production_manager.media_pipeline import inspect_render, write_srt
from modules.video_engine.video_renderer import render_kling_clips


def scene_number_from_shot_id(shot_id: str) -> int | None:
    match = re.match(r"scene-(\d+)-shot-", str(shot_id), re.IGNORECASE)
    return int(match.group(1)) if match else None


def group_clips_by_scene(
    clips: list[dict[str, Any]], scene_numbers: list[int]
) -> list[dict[str, Any]]:
    """Select clips in source order and fail if any requested scene has no footage."""
    wanted = set(int(number) for number in scene_numbers)
    selected = [
        item for item in clips
        if scene_number_from_shot_id(str(item.get("shot_id", ""))) in wanted
    ]
    found = {
        scene_number_from_shot_id(str(item.get("shot_id", "")))
        for item in selected
    }
    missing = sorted(wanted - {number for number in found if number is not None})
    if missing:
        raise ValueError(f"No imported Kling clips found for scene(s): {missing}")
    return selected


def _concat_audio(paths: list[Path], output: Path, ffmpeg: str) -> Path:
    if not paths:
        raise ValueError("At least one scene audio track is required.")
    if len(paths) == 1:
        return paths[0]
    concat_file = output.with_suffix(".concat.txt")
    entries = [f"file '{path.resolve().as_posix().replace(chr(39), chr(92) + chr(39))}'" for path in paths]
    concat_file.write_text("\n".join(entries) + "\n", encoding="utf-8")
    result = subprocess.run(
        [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
         "-c:a", "libmp3lame", "-b:a", "192k", str(output)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if result.returncode:
        raise RuntimeError(result.stderr[-3000:] or "Could not combine scene voice tracks.")
    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError("Combined Short audio was not created.")
    return output


def _prepare_short_audio(
    scene_numbers: list[int],
    voice_manifest: dict[str, Any],
    output_directory: Path,
    content_key: str,
    ffmpeg: str,
) -> tuple[Path, Path]:
    scene_audio = {
        int(item["scene_number"]): item
        for item in voice_manifest.get("scene_audio", [])
    }
    missing = [number for number in scene_numbers if number not in scene_audio]
    if missing:
        raise ValueError(f"Voice manifest has no scene audio for scene(s): {missing}")
    audio_items = [scene_audio[number] for number in scene_numbers]
    audio_paths = [Path(item["audio_path"]).expanduser() for item in audio_items]
    for path in audio_paths:
        if not path.is_file():
            raise FileNotFoundError(f"Scene voice track not found: {path}")
    audio_path = _concat_audio(
        audio_paths, output_directory / f"{content_key}-voice.mp3", ffmpeg
    )

    cues: list[dict[str, Any]] = []
    offset = 0.0
    for number, item in zip(scene_numbers, audio_items):
        start, end = float(item["start"]), float(item["end"])
        duration = end - start
        for segment in voice_manifest.get("segments", []):
            if int(segment.get("scene_number", -1)) != number:
                continue
            cues.append({
                "start": offset + float(segment["start"]) - start,
                "end": offset + float(segment["end"]) - start,
                "text": segment["text"],
                "speaker": segment.get("speaker", ""),
            })
        offset += duration
    subtitle_path = output_directory / f"{content_key}.srt"
    write_srt(cues, subtitle_path)
    return audio_path, subtitle_path


def _absolute_rights_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized = []
    for record in records:
        item = dict(record)
        path = Path(str(item.get("path", ""))).expanduser()
        item["path"] = str(path.resolve())
        normalized.append(item)
    return normalized


def render_weekly_release(
    video_plan_path: str | Path,
    clip_manifest_path: str | Path,
    voice_manifest_path: str | Path,
    rights_file_path: str | Path,
    output_directory: str | Path = "output/videos/weekly",
    *,
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
) -> dict[str, Any]:
    """Render five Shorts and one compilation, reusing one set of Kling clips."""
    plan_file = Path(video_plan_path).expanduser()
    clip_file = Path(clip_manifest_path).expanduser()
    voice_file = Path(voice_manifest_path).expanduser()
    rights_file = Path(rights_file_path).expanduser()
    plan = json.loads(plan_file.read_text(encoding="utf-8-sig"))
    clip_manifest = json.loads(clip_file.read_text(encoding="utf-8-sig"))
    voice_manifest = json.loads(voice_file.read_text(encoding="utf-8-sig"))
    rights_data = json.loads(rights_file.read_text(encoding="utf-8-sig"))
    rights_records = rights_data.get("assets") if isinstance(rights_data, dict) else rights_data
    if not isinstance(rights_records, list):
        raise ValueError("Rights file must contain an assets array or a JSON array.")
    rights_records = _absolute_rights_records(rights_records)
    if not clip_manifest.get("ready_for_assembly"):
        raise ValueError("Kling clip manifest is incomplete.")
    clips = clip_manifest.get("clips", [])
    output = Path(output_directory).expanduser()
    output.mkdir(parents=True, exist_ok=True)
    manifest_dir = output / ".manifests"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    short_results: list[dict[str, Any]] = []

    for short in plan.get("short_video_plan", []):
        content_key = str(short["content_key"])
        scene_numbers = [int(value) for value in short["scene_numbers"]]
        selected = group_clips_by_scene(clips, scene_numbers)
        audio_path, subtitle_path = _prepare_short_audio(
            scene_numbers, voice_manifest, output, content_key, ffmpeg
        )
        manifest = {
            **{key: value for key, value in clip_manifest.items() if key not in {"clips", "assets"}},
            "clips": selected,
            "assets": rights_records,
        }
        short_manifest = manifest_dir / f"{content_key}.json"
        short_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        video_path = output / f"{content_key}.mp4"
        render_kling_clips(
            short_manifest, audio_path, video_path, subtitle_path=subtitle_path,
            ffmpeg=ffmpeg, ffprobe=ffprobe,
        )
        qc = inspect_render(video_path, ffprobe=ffprobe)
        short_results.append({
            "content_key": content_key, "video_path": str(video_path.resolve()),
            "scene_numbers": scene_numbers, "qc": qc,
        })

    compilation = plan.get("compilation_video_plan") or {}
    full_audio = Path(voice_manifest["audio_path"]).expanduser()
    full_subtitles = Path(voice_manifest["subtitle_path"]).expanduser()
    full_manifest = {
        **{key: value for key, value in clip_manifest.items() if key not in {"assets"}},
        "assets": rights_records,
    }
    compilation_manifest = manifest_dir / "weekend-compilation.json"
    compilation_manifest.write_text(json.dumps(full_manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    compilation_path = output / f"{compilation.get('content_key', 'weekend-compilation')}.mp4"
    render_kling_clips(
        compilation_manifest, full_audio, compilation_path,
        subtitle_path=full_subtitles, ffmpeg=ffmpeg, ffprobe=ffprobe,
    )
    compilation_qc = inspect_render(compilation_path, ffprobe=ffprobe)
    report = {
        "shorts": short_results,
        "compilation": {
            "content_key": compilation.get("content_key"),
            "video_path": str(compilation_path.resolve()),
            "qc": compilation_qc,
        },
        "all_technical_qc_passed": (
            all(item["qc"]["passed"] for item in short_results)
            and compilation_qc["passed"]
        ),
        "final_review_required": True,
        "publishing_note": "Only the completed videos are presented for user review; publish only after explicit approval.",
    }
    report_path = output / "weekly-render-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report["report_path"] = str(report_path.resolve())
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Render five Shorts and one weekend compilation from Kling clips.")
    parser.add_argument("--video-plan", required=True)
    parser.add_argument("--clip-manifest", required=True)
    parser.add_argument("--voice-manifest", required=True)
    parser.add_argument("--rights-file", required=True, help="JSON with declared rights/provenance records for every clip and audio file")
    parser.add_argument("--output", default="output/videos/weekly")
    args = parser.parse_args()
    result = render_weekly_release(
        args.video_plan, args.clip_manifest, args.voice_manifest, args.rights_file, args.output
    )
    print(f"Shorts rendered: {len(result['shorts'])}")
    print(f"Compilation: {result['compilation']['video_path']}")
    print(f"Technical QC passed: {result['all_technical_qc_passed']}")
    print(f"Report: {result['report_path']}")
    return 0 if result["all_technical_qc_passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
