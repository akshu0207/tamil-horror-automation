from modules.production_manager.youtube_growth import build_channel_action_plan

def test_measured_retention_signal_ranks_before_comment_heuristics():
    result = build_channel_action_plan(
        [{"video": {"title": "Episode 1"}, "diagnosis": {"diagnostics": [
            {"area": "retention", "evidence": "45% vs baseline 70%",
             "experiment": "Test a faster opening", "confidence": "moderate"}
        ]}}],
        {"v1": {"total_comments_analysed": 10, "theme_counts": {"continuation_request": 3}}},
    )
    assert result["actions"][0]["area"] == "retention"
    assert any(item["area"] == "continuation" for item in result["actions"])

def test_comment_actions_are_low_confidence_and_disclosed():
    result = build_channel_action_plan(
        [], {"v1": {"total_comments_analysed": 5, "theme_counts": {"confusion": 2}}}
    )
    action = result["actions"][0]
    assert action["area"] == "confusion"
    assert action["confidence"] == "low"
    assert "keyword heuristic" in action["source"]

def test_no_evidence_does_not_invent_a_cause():
    result = build_channel_action_plan([], {})
    assert result["actions"][0]["area"] == "observe"
    assert "No reliable" in result["actions"][0]["evidence"]

def test_actions_are_deduplicated_and_capped():
    reports = [{"video": {"title": str(i)}, "diagnosis": {"diagnostics": [
        {"area": "retention", "evidence": "below baseline"},
        {"area": "packaging", "evidence": "below baseline"},
    ]}} for i in range(8)]
    result = build_channel_action_plan(reports, {})
    assert len(result["actions"]) == 2
    assert {item["area"] for item in result["actions"]} == {"retention", "packaging"}
