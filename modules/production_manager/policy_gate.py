"""Pre-publication YouTube policy checklist and fail-closed upload validation.

This is a workflow guardrail, not an automated legal, copyright, moderation,
advertiser-suitability, or YouTube approval service. Human review remains required.
"""
from __future__ import annotations

from typing import Any

_POLICY_VALUES = {
    "ai_disclosure": {"required", "not_required"},
    "community_guidelines": {"reviewed_clear"},
    "advertiser_suitability": {"suitable", "limited_ads_expected", "not_suitable"},
    "rights_review": {"verified"},
}


def build_policy_checklist(*, visual_style: str = "", rights_gate_passed: bool = False) -> dict[str, Any]:
    """Create a conservative checklist for the final-video reviewer."""
    return {
        "schema_version": 1,
        "status": "review_required",
        "visual_style": visual_style or "unspecified",
        "checks": {
            "rights_review": "verified" if rights_gate_passed else "pending",
            "community_guidelines": "pending",
            "advertiser_suitability": "pending",
            "ai_disclosure": "pending",
            "made_for_kids": None,
        },
        "ai_disclosure_guidance": (
            "Choose required if realistic altered/synthetic people, events or places, "
            "or other content requiring YouTube's altered-content disclosure appears. "
            "Do not assume animation automatically decides this; assess the finished video."
        ),
        "review_guidance": (
            "Watch the finished video, including visuals, audio, thumbnail, title and description. "
            "Check current YouTube Community Guidelines, advertiser-friendly rules, rights evidence "
            "and disclosure requirements. Record only evidence-supported decisions."
        ),
        "limitations": (
            "Automated checks cannot guarantee copyright clearance, policy compliance, "
            "advertiser suitability, reach, or monetisation approval."
        ),
    }


def validate_upload_policy(metadata: dict[str, Any]) -> dict[str, Any]:
    """Reject uploads without explicit final policy decisions and kids classification."""
    if not isinstance(metadata, dict):
        raise ValueError("Upload blocked: metadata must be an object.")
    policy = metadata.get("policy_review")
    if not isinstance(policy, dict):
        raise ValueError("Upload blocked: metadata must include a completed policy_review object.")
    if policy.get("status") != "approved":
        raise ValueError("Upload blocked: policy_review.status must be 'approved' after final-video review.")
    checks = policy.get("checks")
    if not isinstance(checks, dict):
        raise ValueError("Upload blocked: policy_review.checks must be an object.")
    for field, allowed in _POLICY_VALUES.items():
        value = checks.get(field)
        if value not in allowed:
            raise ValueError(
                f"Upload blocked: policy_review.checks.{field} must be one of {sorted(allowed)}."
            )
    made_for_kids = checks.get("made_for_kids")
    if not isinstance(made_for_kids, bool):
        raise ValueError("Upload blocked: policy_review.checks.made_for_kids must be explicitly true or false.")
    if metadata.get("made_for_kids") is not made_for_kids:
        raise ValueError("Upload blocked: made_for_kids must match the reviewed policy checklist.")
    return {
        "status": "approved",
        "ai_disclosure": checks["ai_disclosure"],
        "community_guidelines": checks["community_guidelines"],
        "advertiser_suitability": checks["advertiser_suitability"],
        "rights_review": checks["rights_review"],
        "made_for_kids": made_for_kids,
    }
