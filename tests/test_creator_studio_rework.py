from pathlib import Path

import pytest

from modules.production_manager.creator_studio import CreatorStudioStore


def _rejected_review(tmp_path: Path) -> tuple[CreatorStudioStore, int]:
    video = tmp_path / "finished-v1.mp4"
    video.write_bytes(b"fake test video")
    store = CreatorStudioStore(tmp_path / "production.db")
    review_id = store.submit(
        content_key="episode-01",
        title="Episode 01",
        video_path=str(video),
        rights_status="original",
        ai_checks={"technical_qc": "pass"},
    )
    store.decide(review_id, approved=False, note="The ending needs a stronger reveal.")
    return store, review_id


def test_rejection_feedback_is_queued_and_claimable(tmp_path: Path) -> None:
    store, review_id = _rejected_review(tmp_path)

    request_id = store.request_rework(
        review_id, feedback="Strengthen the ending and fix the audio transition."
    )

    queued = store.list_rework_requests()
    assert len(queued) == 1
    assert queued[0]["id"] == request_id
    assert queued[0]["status"] == "queued"
    assert queued[0]["feedback"] == "Strengthen the ending and fix the audio transition."

    claimed = store.claim_rework(request_id)
    assert claimed["review_id"] == review_id
    assert claimed["feedback"] == "Strengthen the ending and fix the audio transition."
    assert store.list_rework_requests()[0]["status"] == "in_progress"


def test_rework_requires_nonempty_feedback_and_rejected_review(tmp_path: Path) -> None:
    video = tmp_path / "finished.mp4"
    video.write_bytes(b"test")
    store = CreatorStudioStore(tmp_path / "production.db")
    pending_id = store.submit(
        content_key="episode-02", title="Episode 02", video_path=str(video)
    )

    with pytest.raises(ValueError, match="feedback is required"):
        store.request_rework(pending_id, feedback="   ")
    with pytest.raises(ValueError, match="only be requested for a rejected video"):
        store.request_rework(pending_id, feedback="Please improve it.")


def test_rework_cannot_be_queued_twice_while_active(tmp_path: Path) -> None:
    store, review_id = _rejected_review(tmp_path)
    store.request_rework(review_id, feedback="Improve the pacing.")

    with pytest.raises(ValueError, match="already active"):
        store.request_rework(review_id, feedback="Try another edit.")


def test_successful_rework_must_return_new_pending_review(tmp_path: Path) -> None:
    store, review_id = _rejected_review(tmp_path)
    request_id = store.request_rework(review_id, feedback="Fix the final scene.")
    store.claim_rework(request_id)

    new_video = tmp_path / "finished-v2.mp4"
    new_video.write_bytes(b"revised test video")
    new_review_id = store.submit(
        content_key="episode-01-v2",
        title="Episode 01 · Revision 2",
        video_path=str(new_video),
        rights_status="original",
        ai_checks={"technical_qc": "pass"},
    )
    store.finish_rework(request_id, result_review_id=new_review_id)

    item = store.list_rework_requests()[0]
    assert item["status"] == "completed"
    assert item["result_review_id"] == new_review_id
    assert store.list_reviews()[0]["status"] == "pending"
