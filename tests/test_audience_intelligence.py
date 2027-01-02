import json
import sqlite3

from modules.director.audience_intelligence import build_audience_brief, load_latest_audience_brief


def test_audience_brief_ignores_small_comment_samples():
    report = {
        "comment_reports": {
            "video-1": {"total_comments_analysed": 4, "theme_counts": {"continuation_request": 4}}
        }
    }
    brief = build_audience_brief(report)
    assert "too small" in brief
    assert "Consider a sequel" not in brief


def test_audience_brief_requires_repeated_theme_and_keeps_guardrails():
    report = {
        "comment_reports": {
            "video-1": {"total_comments_analysed": 10, "theme_counts": {
                "continuation_request": 3, "confusion": 1, "character_interest": 0,
            }}
        },
        "video_reports": [{
            "video": {"title": "Episode One"},
            "diagnosis": {"diagnostics": [{
                "area": "retention", "evidence": "Average viewed percentage below baseline."
            }]},
        }],
    }
    brief = build_audience_brief(report)
    assert "3 of 10" in brief
    assert "only if the current story has a compelling unresolved arc" in brief
    assert "retention (Episode One)" in brief
    assert "preserve genre diversity and originality" in brief


def test_audience_brief_does_not_include_raw_comments_or_authors():
    report = {
        "comment_reports": {
            "video-1": {"total_comments_analysed": 8, "theme_counts": {"continuation_request": 3}}
        },
        "raw_comment": "private viewer text",
        "author": "viewer-account",
    }
    brief = build_audience_brief(report)
    assert "private viewer text" not in brief
    assert "viewer-account" not in brief


def test_load_latest_audience_brief_reads_latest_report(tmp_path):
    database = tmp_path / "production.db"
    with sqlite3.connect(database) as db:
        db.execute("CREATE TABLE youtube_channel_reports (id INTEGER PRIMARY KEY, report_json TEXT NOT NULL)")
        db.execute("INSERT INTO youtube_channel_reports(report_json) VALUES (?)", (json.dumps({
            "comment_reports": {"v": {"total_comments_analysed": 7, "theme_counts": {"confusion": 3}}}
        }),))
    brief = load_latest_audience_brief(database)
    assert "Comprehension signal" in brief


def test_load_latest_audience_brief_is_empty_before_first_sync(tmp_path):
    assert load_latest_audience_brief(tmp_path / "missing.db") == ""
