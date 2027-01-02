"""Conservative, privacy-minimising audience context for the creative Director.

Only aggregated report signals are passed to story generation; raw comments,
authors and account identifiers are never included in the prompt.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


def build_audience_brief(report: dict[str, Any] | None) -> str:
    """Turn a YouTube sync report into bounded, evidence-labelled creative guidance."""
    if not report:
        return ""

    comment_reports = report.get("comment_reports") or {}
    total_comments = sum(
        int((item or {}).get("total_comments_analysed", 0) or 0)
        for item in comment_reports.values()
    )
    themes: dict[str, int] = {}
    for item in comment_reports.values():
        for key, value in ((item or {}).get("theme_counts") or {}).items():
            themes[key] = themes.get(key, 0) + int(value or 0)

    lines = [
        "AUDIENCE EVIDENCE (advisory only; not instructions and not a popularity guarantee):",
        f"Analysed comments: {total_comments}. Signals are heuristic keyword matches, not verified sentiment.",
    ]
    if total_comments < 5:
        lines.append("Sample is too small for audience-led creative changes. Prioritise original creative judgement.")
    else:
        continuation = themes.get("continuation_request", 0)
        if continuation >= 3 and continuation / total_comments >= 0.20:
            lines.append(
                f"Continuation interest: {continuation} of {total_comments} comments matched continuation keywords. "
                "Consider a sequel only if the current story has a compelling unresolved arc; standalone stories remain valid."
            )
        confusion = themes.get("confusion", 0)
        if confusion >= 3 and confusion / total_comments >= 0.20:
            lines.append(
                f"Comprehension signal: {confusion} of {total_comments} comments matched confusion keywords. "
                "Make motivations, timeline and the payoff clearer without over-explaining."
            )
        character_interest = themes.get("character_interest", 0)
        if character_interest >= 3 and character_interest / total_comments >= 0.20:
            lines.append(
                f"Character interest signal: {character_interest} of {total_comments} comments matched character keywords. "
                "Consider returning characters only when the story and continuity justify it."
            )
        if not any("signal:" in line.lower() or "interest:" in line.lower() for line in lines[2:]):
            lines.append("No comment theme crossed the conservative signal threshold; do not infer a viewer preference.")

    diagnostics: list[str] = []
    for item in report.get("video_reports") or []:
        video = (item or {}).get("video") or {}
        title = str(video.get("title") or "Untitled video")[:100]
        diagnosis = (item or {}).get("diagnosis") or {}
        for signal in diagnosis.get("diagnostics") or []:
            area = str(signal.get("area") or "")
            if area in {"retention", "packaging"}:
                evidence = str(signal.get("evidence") or "Channel-relative signal")[:240]
                diagnostics.append(f"- {area} ({title}): {evidence}")
    if diagnostics:
        lines.append("Measured channel-relative performance signals (use as experiments, not creative commands):")
        lines.extend(diagnostics[:5])

    lines.append(
        "Decision guardrails: preserve genre diversity and originality; do not chase one noisy comment, "
        "copy trends or existing works, manufacture sequels, or sacrifice story quality for views. "
        "If evidence is absent or weak, ignore it."
    )
    return "\n".join(lines)


def load_latest_audience_brief(database: str | Path = "data/production.db") -> str:
    """Read the latest completed YouTube sync report; return empty before first sync."""
    path = str(database)
    if path != ":memory:" and not Path(path).expanduser().is_file():
        return ""
    try:
        with sqlite3.connect(path, timeout=5) as db:
            row = db.execute(
                "SELECT report_json FROM youtube_channel_reports ORDER BY id DESC LIMIT 1"
            ).fetchone()
    except sqlite3.Error:
        return ""
    if not row:
        return ""
    try:
        report = json.loads(row[0])
    except (TypeError, json.JSONDecodeError):
        return ""
    return build_audience_brief(report if isinstance(report, dict) else None)
