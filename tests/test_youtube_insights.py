import pytest

from modules.production_manager.youtube_insights import (
    VideoMetrics,
    diagnose_video,
    summarize_comment_themes,
)


def metrics(**changes):
    values = dict(
        video_id="video-1", format="short", views=1000, engaged_views=700,
        average_view_percentage=75.0, impressions=None, impressions_ctr=None,
        likes=80, comments=12, shares=10, subscribers_gained=5,
        days_since_publish=5,
    )
    values.update(changes)
    return VideoMetrics(**values)


def test_short_does_not_get_false_thumbnail_ctr_diagnosis():
    current = metrics()
    baseline = metrics(video_id="baseline", views=5000, average_view_percentage=80)
    result = diagnose_video(current, baseline)
    assert "impressions_ctr" in result.unavailable_metrics
    assert any("Shorts feed exposure" in note for note in result.notes)
    assert all(item.area != "packaging" for item in result.diagnostics)


def test_low_ctr_compared_to_matching_baseline_suggests_packaging_test():
    current = metrics(format="long", views=2000, impressions=2000, impressions_ctr=2.0)
    baseline = metrics(format="long", video_id="baseline", views=5000,
                       impressions=10000, impressions_ctr=4.0)
    result = diagnose_video(current, baseline)
    assert any(item.area == "packaging" for item in result.diagnostics)
    assert "alternative title/thumbnail" in result.diagnostics[0].experiment


def test_retention_diagnosis_compares_against_channel_baseline():
    current = metrics(average_view_percentage=45)
    baseline = metrics(video_id="baseline", views=5000, average_view_percentage=70)
    result = diagnose_video(current, baseline)
    assert any(item.area == "retention" for item in result.diagnostics)


def test_mismatched_video_formats_are_rejected():
    with pytest.raises(ValueError, match="format must match"):
        diagnose_video(metrics(format="short"), metrics(format="long"))


def test_small_sample_is_flagged():
    result = diagnose_video(metrics(views=30), metrics(video_id="baseline"))
    assert result.status == "insufficient_sample"


def test_no_baseline_does_not_invent_cause():
    result = diagnose_video(metrics(), None)
    assert result.status == "insufficient_comparison"
    assert not result.diagnostics


def test_comment_themes_are_transparent_and_can_overlap():
    result = summarize_comment_themes([
        "Super scary! Aathirai part 2 please",
        "ஆதிரை கதை அருமை",
        " ",
    ])
    assert result["total_comments_analysed"] == 2
    assert result["theme_counts"]["positive_reaction"] == 2
    assert result["theme_counts"]["character_interest"] == 2
    assert result["theme_counts"]["continuation_request"] == 1
    assert result["method"] == "keyword_heuristic"


def test_empty_comment_list_is_safe():
    result = summarize_comment_themes([])
    assert result["total_comments_analysed"] == 0
