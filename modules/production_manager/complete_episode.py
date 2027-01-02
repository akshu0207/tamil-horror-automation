"""Finish a Director episode after Google Flow clips have been downloaded locally.

No Flow login, generation, credit spending, or YouTube uploads occur here.
"""
from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from modules.director.rights_gate import expand_source_policies
from modules.director.screenplay import Screenplay
from modules.production_manager.clip_ingest import import_video_clips
from modules.production_manager.episode_packager import create_episode_release_files
from modules.production_manager.store import ProductionStore
from modules.production_manager.creator_studio import CreatorStudioStore
from modules.production_manager.policy_gate import build_policy_checklist
from modules.production_manager.weekly_renderer import render_weekly_release
from modules.voice_engine.screenplay_voice import generate_screenplay_audio_sync


def next_monday(today: date | None = None) -> date:
    current = today or date.today()
    return current + timedelta(days=(7 - current.weekday()) % 7 or 7)


def _required_render_assets(clip_manifest: dict[str, Any], voice_manifest: dict[str, Any], video_plan: dict[str, Any], output_directory: Path) -> list[dict[str, str]]:
    assets: list[dict[str, str]] = []
    for item in clip_manifest.get("clips", []):
        assets.append({"path": str(Path(item["path"]).expanduser().resolve()), "media_type": "video", "source_id": "google_flow"})
    audio_paths = [voice_manifest["audio_path"]]
    audio_paths.extend(item["audio_path"] for item in voice_manifest.get("scene_audio", []))
    for short in video_plan.get("short_video_plan", []):
        if len(short["scene_numbers"]) > 1:
            audio_paths.append(str(output_directory / f"{short['content_key']}-voice.mp3"))
    seen: set[str] = set()
    for value in audio_paths:
        path = Path(value).expanduser().resolve()
        if str(path) not in seen:
            seen.add(str(path))
            assets.append({"path": str(path), "media_type": "audio", "source_id": "edge_tts"})
    return assets


def _write_rights_template(destination: Path, source_assets: list[dict[str, str]]) -> Path:
    sources: dict[str, dict[str, Any]] = {}
    for asset in source_assets:
        sources.setdefault(asset["source_id"], {
            "reviewed_for_monetized_youtube": False, "rights_basis": "", "creator": "",
            "creation_method": "", "license_name": "", "license_url": "", "evidence_ref": "",
            "public_domain_basis": "", "jurisdiction": "", "attribution": "",
            "note": "Review current provider terms and enter only evidence-supported claims. This declaration is not independent legal verification.",
        })
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps({"sources": sources}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destination


def complete_episode(production_artifact: str | Path, flow_package: str | Path, *, flow_inbox: str | Path = "input/flow", rights_file: str | Path, week_start: date | None = None, series_name: str = "Kadhoviyam Originals", database: str | Path = "data/production.db", output_directory: str | Path = "output") -> dict[str, Any]:
    """Import Google Flow clips, generate Tamil audio, render six videos and request final review."""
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
    clip_result = import_video_clips(flow_package, flow_inbox, root / "assets" / "clips" / screenplay.episode_id, clip_manifest_path, provider="google_flow")
    if clip_result["episode_id"] != screenplay.episode_id:
        raise ValueError("animation package episode_id does not match the Director production artifact.")
    if not clip_result["ready_for_assembly"]:
        return {"status": "waiting_for_flow_clips", "episode_id": screenplay.episode_id, "clip_manifest": str(clip_manifest_path.resolve()), "missing_shot_ids": clip_result["missing_shot_ids"], "ambiguous_shots": clip_result["ambiguous_shots"], "unmatched_files": clip_result["unmatched_files"], "next_action": "Download the missing Google Flow shots, name each file with its exact shot ID, and run this command again."}

    audio_directory = root / "audio" / screenplay.episode_id
    voice_manifest_path = audio_directory / f"{screenplay.episode_id}-voice-manifest.json"
    if voice_manifest_path.is_file():
        cached = json.loads(voice_manifest_path.read_text(encoding="utf-8-sig"))
        cached_paths = [Path(cached.get("audio_path", "")), Path(cached.get("subtitle_path", ""))]
        cached_paths.extend(Path(item.get("audio_path", "")) for item in cached.get("scene_audio", []))
        reusable = cached.get("episode_id") == screenplay.episode_id and all(path.is_file() for path in cached_paths)
    else:
        reusable = False
    if reusable:
        audio_result = {"audio_path": Path(cached["audio_path"]), "subtitle_path": Path(cached["subtitle_path"]), "manifest_path": voice_manifest_path, "reused": True}
    else:
        audio_result = generate_screenplay_audio_sync(screenplay, audio_directory)
        audio_result["reused"] = False

    release_files = create_episode_release_files(artifact_path, week_start or next_monday(), root / "releases", series_name=series_name)
    video_plan = json.loads(release_files["video_plan"].read_text(encoding="utf-8-sig"))
    clip_manifest = json.loads(clip_manifest_path.read_text(encoding="utf-8-sig"))
    voice_manifest = json.loads(Path(audio_result["manifest_path"]).read_text(encoding="utf-8-sig"))
    render_directory = root / "videos" / "weekly"
    source_assets = _required_render_assets(clip_manifest, voice_manifest, video_plan, render_directory)
    rights_path = Path(rights_file).expanduser()
    template_path = root / "production" / f"{screenplay.episode_id}-rights-template.json"
    if not rights_path.is_file():
        _write_rights_template(template_path, source_assets)
        return {"status": "awaiting_source_policy", "episode_id": screenplay.episode_id, "clip_manifest": str(clip_manifest_path.resolve()), "voice_manifest": str(Path(audio_result["manifest_path"]).resolve()), "rights_template": str(template_path.resolve()), "next_action": "Review each source's current terms once, fill the source policy truthfully, save it at --rights-file, and rerun. Rendering remains blocked until policies are reviewed."}

    rights_data = json.loads(rights_path.read_text(encoding="utf-8-sig"))
    policies = rights_data.get("sources") if isinstance(rights_data, dict) else None
    try:
        resolved_records = expand_source_policies(source_assets, policies)
        resolved_paths = [str(Path(item["path"]).resolve()) for item in resolved_records]
        required_paths = [str(Path(item["path"]).resolve()) for item in source_assets]
        if len(resolved_paths) != len(set(resolved_paths)) or set(resolved_paths) != set(required_paths):
            raise ValueError("Source policies did not resolve to exactly the required production assets.")
    except (TypeError, ValueError) as exc:
        _write_rights_template(template_path, source_assets)
        return {"status": "blocked_by_source_policy", "episode_id": screenplay.episode_id, "error": str(exc), "rights_template": str(template_path.resolve()), "next_action": "Correct the reusable source policies using truthful, current evidence, then rerun."}

    resolved_rights_path = root / "production" / (screenplay.episode_id + "-resolved-rights.json")
    resolved_rights_path.parent.mkdir(parents=True, exist_ok=True)
    resolved_rights_path.write_text(json.dumps({"assets": resolved_records}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    render_report = render_weekly_release(release_files["video_plan"], clip_manifest_path, audio_result["manifest_path"], resolved_rights_path, render_directory)
    approval_targets: list[str] = []
    review_ids: list[int] = []
    review_titles: list[str] = []
    if render_report["all_technical_qc_passed"]:
        release = json.loads(release_files["weekly_release"].read_text(encoding="utf-8-sig"))
        targets = [item["content_key"] for item in release["weekday_shorts"]]
        targets.append(release["weekend_compilation"]["content_key"])
        store = ProductionStore(database)
        creator_store = CreatorStudioStore(database)
        metadata = json.loads(release_files["metadata"].read_text(encoding="utf-8-sig"))
        rendered_videos = list(render_report.get("shorts", [])) + [render_report["compilation"]]
        rendered_by_key = {item["content_key"]: item for item in rendered_videos}
        for content_key in targets:
            store.request_approval("youtube_upload", content_key, note="Final video passed technical QC. User must review the completed MP4 and explicitly approve publishing.")
            approval_targets.append(content_key)
            rendered = rendered_by_key.get(content_key)
            if rendered is None:
                raise ValueError(f"Render report is missing the completed video for {content_key}.")
            publishing = metadata.get(content_key, {})
            review_titles.append(str(publishing.get("title") or content_key))
            review_ids.append(creator_store.submit_once(
                content_key=content_key,
                title=str(publishing.get("title") or content_key),
                video_path=str(rendered.get("video_path") or ""),
                description=str(publishing.get("description") or ""),
                rights_status="needs_review",
                ai_checks={
                    "technical_qc": rendered.get("qc", {}),
                    "episode_id": screenplay.episode_id,
                    "source_policy_gate": "passed",
                    "final_video_review_required": True,
                    "youtube_policy_checklist": build_policy_checklist(
                        visual_style=str(run.get("visual_style") or "cinematic 3D anime"),
                        rights_gate_passed=True,
                    ),
                },
            ))

    if review_ids:
        try:
            from modules.production_manager.notification_outbox import notify_review_ready
            notify_review_ready(
                episode_id=screenplay.episode_id, review_ids=review_ids,
                titles=review_titles, database=database,
            )
        except Exception as notification_error:
            print(f"[Kadhoviyam notification] Review-ready alert was not queued: {notification_error}")

    report = {"status": "awaiting_final_video_review" if render_report["all_technical_qc_passed"] else "blocked_by_technical_qc", "episode_id": screenplay.episode_id, "clip_manifest": str(clip_manifest_path.resolve()), "audio": {"audio_path": str(Path(audio_result["audio_path"]).resolve()), "subtitle_path": str(Path(audio_result["subtitle_path"]).resolve()), "voice_manifest": str(Path(audio_result["manifest_path"]).resolve()), "reused": audio_result["reused"]}, "release_files": {key: str(value.resolve()) for key, value in release_files.items()}, "render_report": render_report, "pending_youtube_approval_targets": approval_targets, "creator_studio_review_ids": review_ids, "human_checkpoint": "Review only the six completed MP4 videos. Approve or reject publishing; no intermediate creative approvals are requested.", "publishing_note": "No video has been uploaded or scheduled by this finalizer."}
    report_path = root / "production" / f"{screenplay.episode_id}-final-review.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report["report_path"] = str(report_path.resolve())
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Finish an episode after Google Flow downloads: Tamil audio, Shorts, compilation and final review.")
    parser.add_argument("--artifact", required=True, help="Director production artifact JSON")
    parser.add_argument("--package", required=True, help="animation shot package JSON")
    parser.add_argument("--inbox", default="input/flow", help="Folder containing downloaded Google Flow clips")
    parser.add_argument("--rights-file", required=True, help="Reusable source rights policies JSON")
    parser.add_argument("--week-start", help="Optional Monday date YYYY-MM-DD; defaults to next Monday")
    parser.add_argument("--series-name", default="Kadhoviyam Originals")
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
    try:
        result = complete_episode(args.artifact, args.package, flow_inbox=args.inbox, rights_file=args.rights_file, week_start=start, series_name=args.series_name, database=args.database, output_directory=args.output)
        if result.get("status") in {"awaiting_source_policy", "blocked_by_source_policy", "blocked_by_technical_qc"}:
            try:
                from modules.production_manager.notification_outbox import notify_event
                notify_event(
                    "production_attention",
                    details=f"Episode: {result.get('episode_id', 'unknown')}\\nStatus: {result.get('status')}\\nDetails: {result.get('error') or result.get('next_action') or 'Review the finalizer report.'}",
                    dedupe_key=f"production-attention:{result.get('episode_id')}:{result.get('status')}",
                    database=args.database,
                )
            except Exception as notification_error:
                print(f"[Kadhoviyam notification] Could not queue production alert: {notification_error}")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["status"] == "awaiting_final_video_review" else 2
    except Exception as exc:
        try:
            from modules.production_manager.notification_outbox import notify_event
            notify_event(
                "production_attention", details=f"Production finalizer failed.\\nError: {type(exc).__name__}: {exc}",
                dedupe_key=f"production-failure:{Path(args.artifact).stem}:{type(exc).__name__}",
                database=args.database,
            )
        except Exception as notification_error:
            print(f"[Kadhoviyam notification] Could not queue production failure alert: {notification_error}")
        raise


if __name__ == "__main__":
    raise SystemExit(main())
