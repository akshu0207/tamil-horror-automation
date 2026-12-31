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
