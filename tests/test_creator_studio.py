from modules.production_manager.creator_studio import CreatorStudioStore


def test_finished_video_can_be_submitted_and_approved(tmp_path):
    video = tmp_path / "episode.mp4"
    video.write_bytes(b"fake mp4")
    store = CreatorStudioStore(tmp_path / "creator.db")
    review_id = store.submit(
        content_key="ep01-short01", title="Episode one", video_path=str(video),
        rights_status="original", ai_checks={"continuity": "pass"},
    )
    item = store.list_reviews()[0]
    assert item["id"] == review_id
    assert item["status"] == "pending"
    assert item["video_available"] is True
    assert item["ai_checks"]["continuity"] == "pass"
    store.decide(review_id, approved=True, note="Looks good")
    decided = store.list_reviews()[0]
    assert decided["status"] == "approved"
    assert decided["decision_note"] == "Looks good"


def test_rejected_review_is_retained_and_cannot_be_decided_twice(tmp_path):
    video = tmp_path / "episode.mp4"
    video.write_bytes(b"fake mp4")
    store = CreatorStudioStore(tmp_path / "creator.db")
    review_id = store.submit(content_key="ep01", title="Episode", video_path=str(video))
    store.decide(review_id, approved=False, note="Fix audio")
    assert store.list_reviews()[0]["status"] == "rejected"
    try:
        store.decide(review_id, approved=True)
    except ValueError as exc:
        assert "pending" in str(exc)
    else:
        raise AssertionError("A decided review must not be decided again.")


def test_review_requires_existing_finished_video(tmp_path):
    store = CreatorStudioStore(tmp_path / "creator.db")
    try:
        store.submit(content_key="ep01", title="Episode", video_path=str(tmp_path / "missing.mp4"))
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("Missing video must not enter the review queue.")
