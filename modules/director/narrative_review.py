"""Provider-independent narrative review contracts and offline heuristic review.

The offline reviewer reports observable craft signals. It does not claim to
understand plot meaning or guarantee originality.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from modules.director.models import EpisodePitch
from modules.director.screenplay import Screenplay


@dataclass(frozen=True)
class ReviewFinding:
    category: str
    code: str
    severity: str
    message: str
    evidence: str
    suggestion: str


@dataclass(frozen=True)
class NarrativeReviewReport:
    screenplay_id: str
    findings: list[ReviewFinding] = field(default_factory=list)
    reviewer: str = "offline-heuristic"
    limitations: tuple[str, ...] = (
        "This review uses structural and text-pattern heuristics, not human-level story understanding.",
        "It cannot prove global originality or reliably detect every plot, emotional, or continuity contradiction.",
    )

    @property
    def passed(self) -> bool:
        return not any(item.severity == "blocker" for item in self.findings)

    @property
    def blockers(self) -> list[ReviewFinding]:
        return [item for item in self.findings if item.severity == "blocker"]

    @property
    def warnings(self) -> list[ReviewFinding]:
        return [item for item in self.findings if item.severity == "warning"]

    @property
    def score(self) -> int:
        """A transparent heuristic score, not a prediction of audience reception."""
        deductions = sum(25 if item.severity == "blocker" else 8
                         for item in self.findings)
        return max(0, 100 - deductions)


class NarrativeReviewer(Protocol):
    def review(self, episode: EpisodePitch, screenplay: Screenplay) -> NarrativeReviewReport:
        """Review a screenplay and return evidence-backed findings."""


class OfflineNarrativeReviewer:
    """Free deterministic review of completeness and repetitive craft signals."""

    @staticmethod
    def _normalise(value: str) -> str:
        return " ".join(value.casefold().split())

    def review(self, episode: EpisodePitch, screenplay: Screenplay) -> NarrativeReviewReport:
        findings: list[ReviewFinding] = []
        scenes = screenplay.scenes

        if len(scenes) < 4:
            findings.append(ReviewFinding(
                "story_structure", "short_scene_count", "warning",
                "The screenplay has fewer than four scenes.",
                f"Found {len(scenes)} scene(s).",
                "Check whether the story has enough room for setup, escalation, turning point, and resolution.",
            ))

        beats = [self._normalise(scene.emotional_beat) for scene in scenes]
        repeated_beats = sorted({beat for beat in beats if beats.count(beat) > 1})
        if repeated_beats:
            findings.append(ReviewFinding(
                "emotional_progression", "repeated_emotional_beats", "warning",
                "Some scenes repeat the same emotional-beat wording.",
                "; ".join(repeated_beats),
                "Give each scene a distinct emotional change or make the progression explicit.",
            ))

        actions = [self._normalise(scene.visual_action) for scene in scenes]
        repeated_actions = sorted({action for action in actions if actions.count(action) > 1})
        if repeated_actions:
            findings.append(ReviewFinding(
                "visual_storytelling", "repeated_visual_actions", "warning",
                "Some scenes reuse identical visual-action descriptions.",
                "; ".join(repeated_actions),
                "Check whether repeated actions are intentional; otherwise add specific, changing behaviour.",
            ))

        cameras = [self._normalise(scene.camera_direction) for scene in scenes]
        if len(cameras) > 2 and len(set(cameras)) == 1:
            findings.append(ReviewFinding(
                "direction", "single_camera_pattern", "warning",
                "Every scene uses the same camera-direction wording.",
                cameras[0],
                "Consider whether framing should change with reveals, reactions, and emotional turns.",
            ))

        dialogue_scenes = sum(bool(scene.dialogue) for scene in scenes)
        if len(scenes) >= 3 and dialogue_scenes == 1:
            findings.append(ReviewFinding(
                "character_and_dialogue", "dialogue_concentrated", "warning",
                "Dialogue appears in only one scene.",
                f"Dialogue appears in 1 of {len(scenes)} scenes.",
                "Confirm that the largely silent structure is intentional and that character motivation remains clear visually.",
            ))

        if len(episode.characters) > 1:
            speaking = {
                self._normalise(line.character)
                for scene in scenes for line in scene.dialogue
            }
            unused = [
                character.name for character in episode.characters
                if self._normalise(character.name) not in speaking
            ]
            if unused:
                findings.append(ReviewFinding(
                    "character_and_dialogue", "pitched_characters_not_speaking", "warning",
                    "Some pitched characters have no dialogue in this screenplay.",
                    ", ".join(unused),
                    "Confirm these characters have meaningful non-speaking roles or add dialogue where appropriate.",
                ))

        if len(self._normalise(screenplay.hook)) < 12:
            findings.append(ReviewFinding(
                "hook", "thin_hook", "warning",
                "The opening hook is unusually brief.",
                screenplay.hook,
                "Consider making the central curiosity, conflict, or emotional question more concrete.",
            ))

        if len(self._normalise(screenplay.ending)) < 20:
            findings.append(ReviewFinding(
                "ending", "thin_ending", "warning",
                "The ending description is unusually brief.",
                screenplay.ending,
                "Clarify what changes for the protagonist and how the central conflict resolves.",
            ))

        return NarrativeReviewReport(screenplay_id=screenplay.screenplay_id, findings=findings)


class NarrativeReviewEngine:
    """Runs a replaceable reviewer without changing screenplay or canon."""

    def __init__(self, reviewer: NarrativeReviewer | None = None) -> None:
        self.reviewer = reviewer or OfflineNarrativeReviewer()

    def review(self, episode: EpisodePitch, screenplay: Screenplay) -> NarrativeReviewReport:
        if screenplay.episode_id != episode.episode_id:
            raise ValueError("Cannot review a screenplay belonging to a different episode.")
        report = self.reviewer.review(episode, screenplay)
        if report.screenplay_id != screenplay.screenplay_id:
            raise ValueError("Narrative reviewer returned a report for a different screenplay.")
        return report
