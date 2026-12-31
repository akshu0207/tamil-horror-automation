"""Finish a Director episode after the manual Kling website step.

No Kling login, API calls, credit spending, or YouTube uploads occur here.
"""
from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from modules.director.rights_gate import validate_production_assets
from modules.director.screenplay import Screenplay
from modules.production_manager.clip_ingest import import_kling_clips
from modules.production_manager.episode_packager import create_episode_release_files
from modules.production_manager.store import ProductionStore
from modules.production_manager.weekly_renderer import render_weekly_release
from modules.voice_engine.screenplay_voice import generate_screenplay_audio_sync


def next_monday(today: date | None = None) -> date:
    current = today or date.today()
    return current + timedelta(days=(7 - current.weekday()) % 7 or 7)


def _write_rights_template(
    destination: Path, required_paths: list[Path]
) -> Path:
    assets = []
    seen: set[str] = set()
    for path in required_paths:
        resolved = str(path.expanduser().resolve())
        if resolved in seen:
            continue
        seen.add(resolved)
        assets.append({
            "path": resolved,
            "media_type": "video" if path.suffix.casefold() in {".mp4", ".mov", ".mkv", ".webm"} else "audio",
            "rights_basis": "",
            "creator": "",
            "creation_method": "",
            "license_name": "",
            "license_url": "",
            "evidence_ref": "",
            "public_domain_basis": "",
            "jurisdiction": "",
            "note": "Fill only the rights basis and evidence that are factually correct for this exact asset.",
        })
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps({"assets": assets}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return destination


def _required_render_assets(
    clip_manifest: dict[str, Any],
    voice_manifest: dict[str, Any],
    video_plan: dict[str, Any],
    output_directory: Path,
) -> list[Path]:
    paths = [Path(item["path"]).expanduser() for item in clip_manifest.get("clips", [])]
    paths.append(Path(voice_manifest["audio_path"]).expanduser())
    scene_audio = {
        int(item["scene_number"]): Path(item["audio_path"]).expanduser()
        for item in voice_manifest.get("scene_audio", [])
    }
    paths.extend(scene_audio.values())
    for short in video_plan.get("short_video_plan", []):
        numbers = [int(value) for value in short["scene_numbers"]]
        if len(numbers) > 1:
            paths.append(output_directory / f"{short['content_key']}-voice.mp3")
    return paths


def complete_episode(
    production_artifact: str | Path,
    kling_package: str | Path,
    *,
    kling_inbox: str | Path = "input/kling",
    rights_file: str | Path,
    week_start: date | None = None,
    series_name: str = "Tamil Horror Series",
    database: str | Path = "data/production.db",
    output_directory: str | Path = "output",
) -> dict[str, Any]:
    """Import Kling clips, generate Tamil audio, render six videos and request final review."""
    artifact_path = Path(production_artifact).expanduser()
    artifact = json.loads(artifact_path.read_text(encoding="utf-8-sig"))
    run = artifact.get("run", artifact)
    screenplay_data = run.get("screenplay")
    if not isinstance(screenplay_data, dict):
        raise ValueError("Production artifact does not contain a screenplay.")
    screenplay = Screenplay.from_dict(screenplay_data)
    if len(screenplay.scenes) < 5 or not screenplay.next_week_teaser.strip():
        raise ValueError("Director screenplay must contain five scenes and a next-week teaser.")

    root = Path(output_directory).expanduser()
    clip_manifest_path = root / "production" / f"{screenplay.episode_id}-clip-manifest.json"
    clip_result = import_kling_clips(
        kling_package, kling_inbox,
        root / "assets" / "clips" / screenplay.episode_id,
        clip_manifest_path,
    )
    if clip_result["episode_id"] != screenplay.episode_id:
        raise ValueError("Kling package episode_id does not match the Director production artifact.")
    if not clip_result["ready_for_assembly"]:
        return {
            "status": "waiting_for_kling_clips",
            "episode_id": screenplay.episode_id,
            "clip_manifest": str(clip_manifest_path.resolve()),
            "missing_shot_ids": clip_result["missing_shot_ids"],
            "ambiguous_shots": clip_result["ambiguous_shots"],
            "unmatched_files": clip_result["unmatched_files"],
            "next_action": "Generate or download the missing Kling shots, name each file with its exact shot ID, and run this command again.",
        }

    audio_directory = root / "audio" / screenplay.episode_id
    voice_manifest_path = audio_directory / f"{screenplay.episode_id}-voice-manifest.json"
    if voice_manifest_path.is_file():
        cached = json.loads(voice_manifest_path.read_text(encoding="utf-8-sig"))
        cached_paths = [Path(cached.get("audio_path", "")), Path(cached.get("subtitle_path", ""))]
        cached_paths.extend(Path(item.get("audio_path", "")) for item in cached.get("scene_audio", []))
        reusable = (
            cached.get("episode_id") == screenplay.episode_id
            and all(str(path) and path.is_file() for path in cached_paths)
        )
    else:
        reusable = False
    if reusable:
        audio_result = {
            "audio_path": Path(cached["audio_path"]),
            "subtitle_path": Path(cached["subtitle_path"]),
            "manifest_path": voice_manifest_path,
            "reused": True,
        }
    else:
        audio_result = generate_screenplay_audio_sync(screenplay, audio_directory)
        audio_result["reused"] = False

    release_files = create_episode_release_files(
        artifact_path, week_start or next_monday(), root / "releases",
        series_name=series_name,
    )
    video_plan = json.loads(release_files["video_plan"].read_text(encoding="utf-8-sig"))
    clip_manifest = json.loads(clip_manifest_path.read_text(encoding="utf-8-sig"))
    voice_manifest = json.loads(Path(audio_result["manifest_path"]).read_text(encoding="utf-8-sig"))
    render_directory = root / "videos" / "weekly"
    required_paths = _required_render_assets(
        clip_manifest, voice_manifest, video_plan, render_directory
    )
    rights_path = Path(rights_file).expanduser()
    template_path = root / "production" / f"{screenplay.episode_id}-rights-template.json"
    if not rights_path.is_file():
        _write_rights_template(template_path, required_paths)
        return {
            "status": "awaiting_rights_metadata",
            "episode_id": screenplay.episode_id,
            "clip_manifest": str(clip_manifest_path.resolve()),
            "voice_manifest": str(Path(audio_result["manifest_path"]).resolve()),
            "rights_template": str(template_path.resolve()),
            "next_action": "Complete the rights records truthfully, save the file at the --rights-file path, and rerun this command. Rendering remains blocked until every imported clip and audio derivative has a valid record.",
        }

    rights_data = json.loads(rights_path.read_text(encoding="utf-8-sig"))
    records = rights_data.get("assets") if isinstance(rights_data, dict) else rights_data
    try:
        validate_production_assets(records, required_paths, base=Path.cwd())
    except (TypeError, ValueError) as exc:
        _write_rights_template(template_path, required_paths)
        return {
            "status": "blocked_by_rights_metadata",
            "episode_id": screenplay.episode_id,
            "error": str(exc),
            "rights_template": str(template_path.resolve()),
            "next_action": "Correct the rights records for every path in the generated template, then rerun this command.",
        }

    resolved_rights_path = root / "production" / (screenplay.episode_id + "-resolved-rights.json")
    resolved_rights_path.write_text(json.dumps({"assets": records}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    render_report = render_weekly_release(
        release_files["video_plan"], clip_manifest_path,
        audio_result["manifest_path"], resolved_rights_path, render_directory,
    )
    approval_targets: list[str] = []
    if render_report["all_technical_qc_passed"]:
        release = json.loads(release_files["weekly_release"].read_text(encoding="utf-8-sig"))
        targets = [item["content_key"] for item in release["weekday_shorts"]]
        targets.append(release["weekend_compilation"]["content_key"])
        store = ProductionStore(database)
        for content_key in targets:
            store.request_approval(
                "youtube_upload", content_key,
                note="Final video passed technical QC. User must review the completed MP4 and explicitly approve publishing.",
            )
            approval_targets.append(content_key)

    report = {
        "status": "awaiting_final_video_review" if render_report["all_technical_qc_passed"] else "blocked_by_technical_qc",
        "episode_id": screenplay.episode_id,
        "clip_manifest": str(clip_manifest_path.resolve()),
        "audio": {
            "audio_path": str(Path(audio_result["audio_path"]).resolve()),
            "subtitle_path": str(Path(audio_result["subtitle_path"]).resolve()),
            "voice_manifest": str(Path(audio_result["manifest_path"]).resolve()),
            "reused": audio_result["reused"],
        },
        "release_files": {key: str(value.resolve()) for key, value in release_files.items()},
        "render_report": render_report,
        "pending_youtube_approval_targets": approval_targets,
        "human_checkpoint": "Review only the six completed MP4 videos. Approve or reject publishing; no intermediate creative approvals are requested.",
        "publishing_note": "No video has been uploaded or scheduled by this finalizer.",
    }
    report_path = root / "production" / f"{screenplay.episode_id}-final-review.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report["report_path"] = str(report_path.resolve())
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Finish an episode after Kling downloads: Tamil audio, Shorts, compilation and final review."
    )
    parser.add_argument("--artifact", required=True, help="Director production artifact JSON")
    parser.add_argument("--package", required=True, help="Kling shot package JSON")
    parser.add_argument("--inbox", default="input/kling")
    parser.add_argument("--rights-file", required=True, help="Completed rights/provenance JSON for all imported clips and generated audio")
    parser.add_argument("--week-start", help="Optional Monday date YYYY-MM-DD; defaults to next Monday")
    parser.add_argument("--series-name", default="Tamil Horror Series")
    parser.add_argument("--database", default="data/production.db")
    parser.add_argument("--output", default="output")
    args = parser.parse_args()
    if args.week_start:
        try:
            start = date.fromisoformat(args.week_start)
        except ValueError:
            parser.error("--week-start must use YYYY-MM-DD.")
        if start.weekday() != 0:
            parser.error("--week-start must be a Monday.")
    else:
        start = None
    result = complete_episode(
        args.artifact, args.package, kling_inbox=args.inbox,
        rights_file=args.rights_file, week_start=start,
        series_name=args.series_name, database=args.database,
        output_directory=args.output,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "awaiting_final_video_review" else 2


if __name__ == "__main__":
    raise SystemExit(main())
