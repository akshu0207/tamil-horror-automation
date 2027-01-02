from modules.production_manager.creator_studio import CreatorStudioStore
from modules.production_manager.review_publisher import publish_approved_review


def policy():
    evidence = "Original production assets and commercial provider terms checked."
    return {
        "status": "approved",
        "checks": {
            "rights_review": "verified",
            "community_guidelines": "reviewed_clear",
            "advertiser_suitability": "suitable",
            "ai_disclosure": "required",
            "made_for_kids": False,
        },
        "rights_evidence_note": evidence,
    }


def test_publisher_records_awaiting_setup_without_oauth_client(tmp_path):
    video = tmp_path / "episode.mp4"
    video.write_bytes(b"fake mp4")
    store = CreatorStudioStore(tmp_path / "creator.db")
    review_id = store.submit(
        content_key="episode-short-1", title="Episode", video_path=str(video),
        description="Original story.", rights_status="needs_review",
    )
    review_policy = policy()
    store.decide(
        review_id, approved=True, policy_review=review_policy,
        rights_status="original",
        rights_evidence_note=review_policy["rights_evidence_note"],
    )
    result = publish_approved_review(
        review_id, database=str(tmp_path / "creator.db"),
        client_secrets=str(tmp_path / "missing-client.json"),
        token_file=str(tmp_path / "token.json"),
    )
    assert result["status"] == "awaiting_setup"
    assert store.get_review(review_id)["publish_status"] == "awaiting_setup"


def test_publisher_refuses_unapproved_review(tmp_path):
    video = tmp_path / "episode.mp4"
    video.write_bytes(b"fake mp4")
    store = CreatorStudioStore(tmp_path / "creator.db")
    review_id = store.submit(content_key="episode-short-2", title="Episode", video_path=str(video))
    try:
        publish_approved_review(review_id, database=str(tmp_path / "creator.db"))
    except PermissionError as exc:
        assert "approved" in str(exc)
    else:
        raise AssertionError("Unapproved reviews must never upload.")
