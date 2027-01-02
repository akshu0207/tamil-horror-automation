"""Upload an approved Creator Studio review using a separate upload-only OAuth scope.

Uploads default to private. Missing OAuth setup is recorded as awaiting_setup;
no approval is inferred and no public release is performed.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from modules.production_manager.creator_studio import CreatorStudioStore
from modules.production_manager.policy_gate import validate_upload_policy
from modules.production_manager.youtube_api import build_upload_service, upload_approved_video


def publish_approved_review(
    review_id: int, *, database: str = "data/production.db",
    client_secrets: str = "secrets/youtube-client-secret.json",
    token_file: str = "data/youtube-upload-token.json",
) -> dict[str, Any]:
    store = CreatorStudioStore(database)
    review = store.get_review(review_id)
    if review["status"] != "approved":
        raise PermissionError("Only a final-video-approved review can be uploaded.")
    if review["publish_status"] == "uploaded":
        return {"status": "uploaded", "youtube_video_id": review.get("youtube_video_id"),
                "youtube_watch_url": review.get("youtube_watch_url"), "already_uploaded": True}
    if review["rights_status"] not in {"original", "licensed", "public_domain", "permission_granted"}:
        raise PermissionError("Upload blocked: rights classification is not verified.")
    if not review["video_available"]:
        store.set_publish_status(review_id, status="failed", error="Approved video file is missing.")
        raise FileNotFoundError("Approved video file is missing.")

    checks = review.get("ai_checks") or {}
    policy_review = checks.get("policy_review")
    made_for_kids = policy_review.get("checks", {}).get("made_for_kids") if isinstance(policy_review, dict) else None
    validate_upload_policy({
        "title": review["title"], "description": review["description"],
        "made_for_kids": made_for_kids, "policy_review": policy_review,
    })
    if not Path(client_secrets).is_file():
        setup_message = f"YouTube OAuth client file is missing: {client_secrets}"
        store.set_publish_status(review_id, status="awaiting_setup", error=setup_message)
        try:
            from modules.production_manager.notification_outbox import notify_event
            notify_event(
                "upload_failure", details=f"Review #{review_id}: {review['title']}\\nUpload has not started because OAuth setup is missing.\\n{setup_message}",
                dedupe_key=f"upload-awaiting-oauth:{review_id}", database=database,
            )
        except Exception as notification_error:
            print(f"[Kadhoviyam notification] Could not queue OAuth alert: {notification_error}")
        return {"status": "awaiting_setup", "review_id": review_id,
                "message": "Add the YouTube OAuth client file locally, then retry this approved review."}

    store.set_publish_status(review_id, status="uploading")
    try:
        youtube = build_upload_service(client_secrets, token_file)
        result = upload_approved_video(
            youtube, review["video_path"], title=review["title"],
            description=review["description"] or "Kadhoviyam original story.",
            made_for_kids=made_for_kids,
            contains_synthetic_media=policy_review["checks"]["ai_disclosure"] == "required",
            tags=checks.get("youtube_tags", []), privacy_status="private",
        )
        store.set_publish_status(
            review_id, status="uploaded",
            youtube_video_id=result.get("video_id"),
            youtube_watch_url=result.get("watch_url"),
        )
        try:
            from modules.production_manager.notification_outbox import notify_event
            notify_event(
                "upload_success",
                details=f"Review #{review_id}: {review['title']}\\nUploaded privately to YouTube.\\nVideo: {result.get('watch_url') or result.get('video_id', 'uploaded; URL unavailable')}",
                dedupe_key=f"upload-success:{review_id}:{result.get('video_id', '')}", database=database,
            )
        except Exception as notification_error:
            print(f"[Kadhoviyam notification] Could not queue upload success alert: {notification_error}")
        return {"status": "uploaded", "review_id": review_id, **result}
    except Exception as exc:
        store.set_publish_status(review_id, status="failed", error=str(exc))
        try:
            from modules.production_manager.notification_outbox import notify_event
            notify_event(
                "upload_failure", details=f"Review #{review_id}: {review['title']}\\nUpload failed: {type(exc).__name__}: {exc}",
                dedupe_key=f"upload-failure:{review_id}:{type(exc).__name__}", database=database,
            )
        except Exception as notification_error:
            print(f"[Kadhoviyam notification] Could not queue upload failure alert: {notification_error}")
        raise
