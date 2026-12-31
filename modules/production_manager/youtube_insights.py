"""Evidence-based YouTube performance diagnostics.

This module compares a video only with a caller-supplied, format-matched
channel baseline. It does not promise reach or apply universal CTR/retention
benchmarks. Missing or delayed metrics are reported as unavailable.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class VideoMetrics:
    video_id: str
    format: str
    views: int
    engaged_views: int | None = None
    average_view_percentage: float | None = None
    average_view_duration_seconds: float | None = None
    impressions: int | None = None
    impressions_ctr: float | None = None
    likes: int | None = None
    comments: int | None = None
    shares: int | None = None
    subscribers_gained: int | None = None
    days_since_publish: int | None = None


@dataclass(frozen=True)
class Diagnostic:
    area: str
    signal: str
    evidence: str
    confidence: str
    experiment: str


@dataclass(frozen=True)
class VideoDiagnosis:
    video_id: str
    status: str
    diagnostics: tuple[Diagnostic, ...]
    unavailable_metrics: tuple[str, ...]
    notes: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _relative_change(value: float, baseline: float) -> float | None:
    if baseline <= 0:
        return None
    return (value - baseline) / baseline


def diagnose_video(
    current: VideoMetrics,
    baseline: VideoMetrics | None,
    *,
    minimum_views: int = 100,
    minimum_impressions: int = 500,
    weak_relative_change: float = -0.25,
    strong_relative_change: float = 0.20,
) -> VideoDiagnosis:
    """Explain measurable differences; never infer causes from views alone."""
    if current.views < 0:
        raise ValueError("views cannot be negative.")
    if baseline is not None and baseline.format != current.format:
        raise ValueError("baseline format must match current video format.")
    if minimum_views < 1 or minimum_impressions < 1:
        raise ValueError("minimum sample sizes must be positive.")

    unavailable: list[str] = []
    notes: list[str] = []
    diagnostics: list[Diagnostic] = []
    if baseline is None:
        notes.append("No comparable channel baseline supplied; causal diagnosis is unavailable.")
        status = "insufficient_comparison"
    else:
        status = "insufficient_sample" if current.views < minimum_views else "analysed"
        if current.views < minimum_views:
            notes.append(f"Only {current.views} views; wait for a larger sample before strong conclusions.")

        # Thumbnail CTR applies only where YouTube reports impressions. Do not
        # interpret absent Shorts impressions as a poor thumbnail.
        if current.impressions is None or current.impressions_ctr is None:
            unavailable.append("impressions_ctr")
        elif current.impressions < minimum_impressions:
            unavailable.append("impressions_ctr_low_sample")
        elif baseline.impressions_ctr is not None and baseline.impressions_ctr > 0:
            change = _relative_change(current.impressions_ctr, baseline.impressions_ctr)
            if change is not None and change <= weak_relative_change:
                diagnostics.append(Diagnostic(
                    area="packaging", signal="CTR below channel baseline",
                    evidence=f"CTR {current.impressions_ctr:.2f}% vs comparable baseline {baseline.impressions_ctr:.2f}%.",
                    confidence="moderate",
                    experiment="Test one alternative title/thumbnail pair while keeping the video unchanged.",
                ))
            elif change is not None and change >= strong_relative_change:
                diagnostics.append(Diagnostic(
                    area="packaging", signal="CTR above channel baseline",
                    evidence=f"CTR {current.impressions_ctr:.2f}% vs comparable baseline {baseline.impressions_ctr:.2f}%.",
                    confidence="moderate",
                    experiment="Keep the packaging pattern and test the opening separately.",
                ))
        else:
            unavailable.append("baseline_impressions_ctr")

        if current.average_view_percentage is None:
            unavailable.append("average_view_percentage")
        elif baseline.average_view_percentage is not None and baseline.average_view_percentage > 0:
            change = _relative_change(current.average_view_percentage, baseline.average_view_percentage)
            if change is not None and change <= weak_relative_change:
                diagnostics.append(Diagnostic(
                    area="retention", signal="Average viewed percentage below baseline",
                    evidence=f"{current.average_view_percentage:.1f}% vs comparable baseline {baseline.average_view_percentage:.1f}%.",
                    confidence="moderate",
                    experiment="Review the first 3–5 seconds and the largest retention drop; test a faster story hook.",
                ))
            elif change is not None and change >= strong_relative_change:
                diagnostics.append(Diagnostic(
                    area="retention", signal="Average viewed percentage above baseline",
                    evidence=f"{current.average_view_percentage:.1f}% vs comparable baseline {baseline.average_view_percentage:.1f}%.",
                    confidence="moderate",
                    experiment="Preserve the pacing and opening structure in the next episode.",
                ))
        else:
            unavailable.append("baseline_average_view_percentage")

        if current.engaged_views is None:
            unavailable.append("engaged_views")
        elif current.views > 0:
            engaged_share = current.engaged_views / current.views
            notes.append(f"Engaged views are {engaged_share:.1%} of reported views; interpret by video format and date.")

        if current.subscribers_gained is None:
            unavailable.append("subscribers_gained")
        elif current.views >= minimum_views:
            notes.append(f"Subscriber conversion: {current.subscribers_gained / current.views:.2%} gained subscribers per view.")

        if not diagnostics and status == "analysed":
            notes.append("No configured metric is materially below the supplied baseline.")
    if current.format.lower().startswith("short") and current.impressions is None:
        notes.append("Shorts feed exposure is not represented by standard thumbnail impressions; do not diagnose it as low CTR.")
    if current.days_since_publish is not None and current.days_since_publish < 3:
        notes.append("Early performance is provisional; allow analytics processing time before judging the video.")

    return VideoDiagnosis(
        video_id=current.video_id,
        status=status,
        diagnostics=tuple(diagnostics),
        unavailable_metrics=tuple(sorted(set(unavailable))),
        notes=tuple(notes),
    )


def summarize_comment_themes(comments: Iterable[str]) -> dict[str, Any]:
    """Lightweight transparent keyword signals; not a sentiment model."""
    buckets = {
        "positive_reaction": ("super", "நல்லா", "அருமை", "பிடிச்ச", "scary", "தெறிக்க", "semma", "சூப்பர்"),
        "confusion": ("புரியல", "என்ன நடந்தது", "confused", "meaning", "why", "எப்படி"),
        "continuation_request": ("next episode", "part 2", "அடுத்த", "தொடர", "more episodes", "next part"),
        "character_interest": ("ஆதிரை", "aathirai", "கிச்சு", "kichu", "character"),
        "audio_or_visual_feedback": ("audio", "voice", "sound", "music", "visual", "animation", "சத்தம்", "குரல்"),
        "story_feedback": ("story", "கதை", "ending", "முடிவு", "twist", "climax"),
    }
    counts = {name: 0 for name in buckets}
    total = 0
    for raw in comments:
        comment = raw.casefold()
        if not comment.strip():
            continue
        total += 1
        for name, terms in buckets.items():
            if any(term.casefold() in comment for term in terms):
                counts[name] += 1
    return {
        "total_comments_analysed": total,
        "theme_counts": counts,
        "method": "keyword_heuristic",
        "warning": "Themes can overlap; this is not reliable sentiment classification. Human review is required.",
    }
