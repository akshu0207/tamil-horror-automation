from modules.production_manager.publishing_pack import build_publishing_pack


def test_short_pack_builds_relevant_tamil_metadata_draft():
    pack = build_publishing_pack(
        title="அந்த வீடு விழித்தது", synopsis="Aathirai hears a voice from a locked room.",
        series_name="ஆதிரை", content_format="short",
        keywords=["Tamil horror", "locked room"], character_names=["ஆதிரை"],
        episode_number=1,
    )
    assert "Tamil Horror Short" in pack.title
    assert len(pack.hashtags) <= 3
    assert "#ஆதிரை" in pack.hashtags
    assert "locked room" in pack.tags
    assert "not a promise of reach" in pack.notes[0]


def test_compilation_pack_is_distinct_and_title_is_bounded():
    pack = build_publishing_pack(
        title="A" * 120, synopsis="Full story synopsis.", series_name="Aathirai",
        content_format="compilation",
    )
    assert "Tamil Horror Story" in pack.title
    assert len(pack.title) <= 100


def test_pack_rejects_missing_or_invalid_inputs():
    import pytest

    with pytest.raises(ValueError, match="content_format"):
        build_publishing_pack(title="x", synopsis="y", series_name="z", content_format="reel")
    with pytest.raises(ValueError, match="required"):
        build_publishing_pack(title="", synopsis="y", series_name="z", content_format="short")
