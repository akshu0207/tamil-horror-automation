import pytest

from modules.director.originality import audit_against_archive, normalize, similarity


def test_normalize_handles_unicode_and_whitespace():
    assert normalize("  Hello,   WORLD! ") == "hello world"


def test_similarity_is_high_for_near_duplicate_text():
    assert similarity(
        "A girl finds a letter hidden beneath the old floorboards.",
        "A girl finds a letter hidden beneath the old floorboard.",
    ) > 0.85


def test_archive_audit_flags_close_internal_collision():
    result = audit_against_archive(
        "A girl finds a letter hidden beneath the old floorboards.",
        {"episode-1": "A girl finds a letter hidden beneath the old floorboards."},
    )
    assert result["passed"] is False
    assert result["similar_to"] == "episode-1"


def test_archive_audit_passes_distinct_concept():
    result = audit_against_archive(
        "A village musician builds a rain instrument to restore a silent river.",
        {"episode-1": "A girl finds a letter hidden beneath the old floorboards."},
    )
    assert result["passed"] is True


def test_archive_audit_rejects_empty_candidate():
    result = audit_against_archive("  ", {})
    assert result["passed"] is False
