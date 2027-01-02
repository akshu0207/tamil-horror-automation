import pytest

from modules.production_manager.policy_gate import build_policy_checklist, validate_upload_policy


def test_new_final_video_review_starts_with_conservative_pending_checklist():
    checklist = build_policy_checklist(
        visual_style="cinematic 3D anime",
        rights_gate_passed=True,
    )
    assert checklist["status"] == "review_required"
    assert checklist["checks"]["rights_review"] == "pending"
    assert checklist["checks"]["ai_disclosure"] == "pending"
    assert checklist["checks"]["community_guidelines"] == "pending"
    assert checklist["checks"]["advertiser_suitability"] == "pending"
    assert checklist["checks"]["made_for_kids"] is None
    assert "cannot guarantee" in checklist["limitations"]


def test_upload_is_blocked_without_policy_review():
    with pytest.raises(ValueError, match="policy_review"):
        validate_upload_policy({"title": "Story", "made_for_kids": False})


def test_upload_is_blocked_until_every_policy_check_is_explicit():
    metadata = {
        "made_for_kids": False,
        "policy_review": {
            "status": "approved",
            "checks": {
                "rights_review": "verified",
                "community_guidelines": "reviewed_clear",
                "advertiser_suitability": "suitable",
                "ai_disclosure": "required",
                "made_for_kids": False,
            },
        },
    }
    result = validate_upload_policy(metadata)
    assert result["status"] == "approved"
    assert result["ai_disclosure"] == "required"
    assert result["made_for_kids"] is False


@pytest.mark.parametrize("field,value", [
    ("rights_review", "pending"),
    ("community_guidelines", "pending"),
    ("advertiser_suitability", "unknown"),
    ("ai_disclosure", "maybe"),
])
def test_upload_is_blocked_for_unresolved_policy_check(field, value):
    checks = {
        "rights_review": "verified",
        "community_guidelines": "reviewed_clear",
        "advertiser_suitability": "suitable",
        "ai_disclosure": "not_required",
        "made_for_kids": False,
    }
    checks[field] = value
    with pytest.raises(ValueError, match=field):
        validate_upload_policy({
            "made_for_kids": False,
            "policy_review": {"status": "approved", "checks": checks},
        })


def test_upload_is_blocked_if_kids_setting_does_not_match_review():
    with pytest.raises(ValueError, match="must match"):
        validate_upload_policy({
            "made_for_kids": True,
            "policy_review": {
                "status": "approved",
                "checks": {
                    "rights_review": "verified",
                    "community_guidelines": "reviewed_clear",
                    "advertiser_suitability": "suitable",
                    "ai_disclosure": "not_required",
                    "made_for_kids": False,
                },
            },
        })
