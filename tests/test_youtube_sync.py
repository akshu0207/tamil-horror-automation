from modules.production_manager.youtube_sync import classify_format, duration_seconds


def test_duration_seconds_handles_hours_minutes_and_seconds():
    assert duration_seconds("PT1H2M3S") == 3723
    assert duration_seconds("PT45S") == 45
    assert duration_seconds("PT2M") == 120


def test_duration_parser_rejects_invalid_iso_duration():
    assert duration_seconds("45 seconds") is None
    assert duration_seconds("") is None


def test_video_format_classification_uses_three_minute_candidate_boundary():
    assert classify_format("PT60S") == "short_candidate"
    assert classify_format("PT180S") == "short_candidate"
    assert classify_format("PT181S") == "long_candidate"
    assert classify_format("PT2M") == "short_candidate"
    assert classify_format("unknown") == "unknown"


def test_youtube_report_is_persisted_for_dashboard(tmp_path):
    from modules.production_manager.youtube_sync import YouTubeSyncStore

    store = YouTubeSyncStore(tmp_path / "youtube.db")
    store.save_report({"video_reports": [{"video": {"title": "Pilot"}}], "warnings": []})
    summary = store.dashboard_summary()
    assert summary["latest_report"]["video_reports"][0]["video"]["title"] == "Pilot"


def test_sync_rejects_reversed_date_range_before_network_calls(tmp_path):
    from modules.production_manager.youtube_sync import YouTubeSyncService, YouTubeSyncStore

    service = YouTubeSyncService(None, None, store=YouTubeSyncStore(tmp_path / "sync.db"))
    try:
        service.sync(start_date="2027-02-01", end_date="2027-01-01")
    except ValueError as exc:
        assert "on or before" in str(exc)
    else:
        raise AssertionError("Expected reversed date range to be rejected")
