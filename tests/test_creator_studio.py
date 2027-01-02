from modules.production_manager.creator_studio import CreatorStudioStore


def approved_policy():
    evidence = "Original production assets and provider commercial-use terms reviewed."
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
    policy = approved_policy()
    store.decide(
        review_id, approved=True, note="Looks good", policy_review=policy,
        rights_status="original", rights_evidence_note=policy["rights_evidence_note"],
    )
    decided = store.list_reviews()[0]
    assert decided["status"] == "approved"
    assert decided["decision_note"] == "Looks good"
    assert decided["publish_status"] == "queued"
    assert decided["ai_checks"]["policy_review"]["status"] == "approved"


def test_rejected_review_is_retained_and_cannot_be_decided_twice(tmp_path):
    video = tmp_path / "episode.mp4"
    video.write_bytes(b"fake mp4")
    store = CreatorStudioStore(tmp_path / "creator.db")
    review_id = store.submit(content_key="ep01", title="Episode", video_path=str(video))
    store.decide(review_id, approved=False, note="Fix audio")
    assert store.list_reviews()[0]["status"] == "rejected"
    try:
        policy = approved_policy()
        store.decide(
            review_id, approved=True, policy_review=policy, rights_status="original",
            rights_evidence_note=policy["rights_evidence_note"],
        )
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



def test_approval_requires_complete_policy_and_rights_evidence(tmp_path):
    video = tmp_path / "episode.mp4"
    video.write_bytes(b"fake mp4")
    store = CreatorStudioStore(tmp_path / "creator.db")
    review_id = store.submit(content_key="ep02", title="Episode two", video_path=str(video))
    try:
        store.decide(review_id, approved=True)
    except ValueError as exc:
        assert "policy checklist" in str(exc)
    else:
        raise AssertionError("Approval without policy review must be blocked.")
    policy = approved_policy()
    try:
        store.decide(
            review_id, approved=True, policy_review=policy,
            rights_status="original", rights_evidence_note="too short",
        )
    except ValueError as exc:
        assert "rights evidence" in str(exc)
    else:
        raise AssertionError("Approval without meaningful rights evidence must be blocked.")
    assert store.list_reviews()[0]["status"] == "pending"


def test_upload_status_is_durable_and_only_approved_reviews_can_upload(tmp_path):
    video = tmp_path / "episode.mp4"
    video.write_bytes(b"fake mp4")
    store = CreatorStudioStore(tmp_path / "creator.db")
    review_id = store.submit(content_key="ep03", title="Episode three", video_path=str(video))
    try:
        store.set_publish_status(review_id, status="uploading")
    except ValueError as exc:
        assert "approved" in str(exc)
    else:
        raise AssertionError("Pending reviews must not enter upload workflow.")
    policy = approved_policy()
    store.decide(
        review_id, approved=True, policy_review=policy, rights_status="original",
        rights_evidence_note=policy["rights_evidence_note"],
    )
    store.set_publish_status(review_id, status="awaiting_setup", error="OAuth client missing")
    result = store.get_review(review_id)
    assert result["publish_status"] == "awaiting_setup"
    assert result["publish_error"] == "OAuth client missing"
