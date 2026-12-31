"""Evidence-ranked YouTube growth actions; never a reach predictor."""
from __future__ import annotations
from collections import Counter
from typing import Any

_ACTIONS = {
    "retention": ("Improve the opening and pacing", "Review the first 3–5 seconds and the largest available retention drop. Test one clearer story hook in the next comparable upload."),
    "packaging": ("Run one title/thumbnail experiment", "Test one alternative title/thumbnail pair while keeping the video itself unchanged."),
    "continuation": ("Strengthen the episode cliffhanger", "Viewers asked for continuation. Make the next episode connection clear only when the story supports it."),
    "confusion": ("Clarify story comprehension", "Review original comments and check whether character motivation, timeline or ending needs a clearer visual or dialogue cue."),
    "audio": ("Review dialogue and sound mix", "Inspect Tamil dialogue clarity, loudness consistency and whether effects mask speech."),
    "story": ("Review the story payoff", "Read original feedback and check whether setup, reveal and ending feel connected."),
}

def build_channel_action_plan(video_reports: list[dict[str, Any]], comment_reports: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Rank observable signals above low-confidence comment keyword themes."""
    actions: list[dict[str, Any]] = []
    for report in video_reports:
        video = report.get("video") or {}
        title = str(video.get("title") or video.get("video_id") or "Untitled video")
        for signal in (report.get("diagnosis") or {}).get("diagnostics", []):
            area = str(signal.get("area", ""))
            if area not in {"retention", "packaging"}:
                continue
            heading, fallback = _ACTIONS[area]
            actions.append({
                "priority": 1 if area == "retention" else 2, "area": area, "title": heading,
                "evidence": f"{title}: {signal.get('evidence', 'Channel-relative signal observed.')}",
                "experiment": signal.get("experiment") or fallback,
                "confidence": signal.get("confidence", "moderate"),
                "source": "YouTube Analytics comparison",
            })
    themes: Counter[str] = Counter()
    comment_count = 0
    for report in comment_reports.values():
        comment_count += int(report.get("total_comments_analysed", 0))
        for key, value in (report.get("theme_counts") or {}).items():
            themes[key] += int(value or 0)
    for key, area in {
        "continuation_request": "continuation", "confusion": "confusion",
        "audio_or_visual_feedback": "audio", "story_feedback": "story",
    }.items():
        count = themes[key]
        if count:
            heading, experiment = _ACTIONS[area]
            actions.append({
                "priority": 3, "area": area, "title": heading,
                "evidence": f"{count} keyword-matched comment(s) across {comment_count} analysed comments.",
                "experiment": experiment, "confidence": "low",
                "source": "Tamil/English keyword heuristic; human review required",
            })
    actions.sort(key=lambda item: item["priority"])
    selected: list[dict[str, Any]] = []
    seen: set[str] = set()
    for action in actions:
        if action["area"] not in seen:
            selected.append(action)
            seen.add(action["area"])
        if len(selected) >= 5:
            break
    if not selected:
        selected = [{
            "priority": 4, "area": "observe", "title": "Collect more comparable evidence",
            "evidence": "No reliable below-baseline signal or actionable comment theme was available.",
            "experiment": "Keep the next release consistent and wait for a larger, format-matched sample.",
            "confidence": "low", "source": "Insufficient actionable evidence",
        }]
    return {
        "actions": selected, "diagnostic_video_count": len(video_reports),
        "comment_count_analysed": comment_count, "theme_counts": dict(themes),
        "method": "evidence-ranked rules; no reach prediction",
        "guardrails": [
            "Do not infer causes from views alone.",
            "Comment themes are keyword matches, not reliable sentiment analysis.",
            "Change one major creative variable at a time where practical.",
            "Review original comments and the video before changing the story.",
        ],
    }
