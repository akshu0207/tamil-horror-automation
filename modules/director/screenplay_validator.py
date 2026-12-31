"""Deterministic structural and registered-character screenplay checks.

This gate validates facts represented in project data. It deliberately does not
claim to detect every semantic or narrative contradiction.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from modules.director.continuity import ContinuityStore
from modules.director.models import EpisodePitch
from modules.director.screenplay import Screenplay
from modules.director.tamil_integrity import inspect_tamil_text


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str
    severity: str = "error"


@dataclass(frozen=True)
class ValidationReport:
    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not any(issue.severity == "error" for issue in self.issues)

    @property
    def errors(self) -> list[ValidationIssue]:
        return [issue for issue in self.issues if issue.severity == "error"]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [issue for issue in self.issues if issue.severity == "warning"]


class ScreenplayValidator:
    """Validate screenplay structure, speakers, metadata, and registered identities."""

    @staticmethod
    def _normalise(value: str) -> str:
        return " ".join(value.casefold().split())

    def validate(
        self,
        episode: EpisodePitch,
        screenplay: Screenplay,
        *,
        continuity_store: ContinuityStore | None = None,
        world_id: str | None = None,
    ) -> ValidationReport:
        issues: list[ValidationIssue] = []

        if screenplay.episode_id != episode.episode_id:
            issues.append(ValidationIssue(
                "episode_id_mismatch", "Screenplay references a different episode."
            ))
        if screenplay.title != episode.title or screenplay.genre != episode.genre:
            issues.append(ValidationIssue(
                "episode_metadata_mismatch", "Screenplay title or genre differs from its episode pitch."
            ))
        if screenplay.language != episode.language:
            issues.append(ValidationIssue(
                "language_mismatch", "Screenplay language differs from its episode pitch."
            ))

        expected = list(range(1, len(screenplay.scenes) + 1))
        actual = [scene.number for scene in screenplay.scenes]
        if actual != expected:
            issues.append(ValidationIssue(
                "scene_number_sequence", "Scene numbers must be sequential starting at 1."
            ))
        if not screenplay.scenes:
            issues.append(ValidationIssue(
                "no_scenes", "Screenplay must contain at least one scene."
            ))

        pitch_names = [self._normalise(c.name) for c in episode.characters]
        if len(pitch_names) != len(set(pitch_names)):
            issues.append(ValidationIssue(
                "duplicate_pitch_character", "Episode pitch contains duplicate character names."
            ))
        known_names = set(pitch_names)
        speakers = {
            self._normalise(line.character)
            for scene in screenplay.scenes for line in scene.dialogue
        }
        for speaker in sorted(speakers - known_names):
            issues.append(ValidationIssue(
                "unknown_dialogue_speaker",
                f"Dialogue speaker '{speaker}' is not declared in the episode pitch."
            ))
        if not speakers:
            issues.append(ValidationIssue(
                "no_dialogue", "Screenplay must contain at least one dialogue line."
            ))

        if screenplay.language.casefold() in {"ta", "tamil"}:
            for scene in screenplay.scenes:
                for line_index, line in enumerate(scene.dialogue, start=1):
                    for text_issue in inspect_tamil_text(line.text, require_tamil=True):
                        issues.append(ValidationIssue(
                            f"tamil_{text_issue.code}",
                            f"Scene {scene.number}, dialogue {line_index}: {text_issue.message}",
                            severity=text_issue.severity,
                        ))

        if world_id is not None:
            if continuity_store is None:
                issues.append(ValidationIssue(
                    "missing_continuity_store",
                    "A ContinuityStore is required to validate a world-bound screenplay."
                ))
            else:
                if continuity_store.get_world(world_id) is None:
                    issues.append(ValidationIssue(
                        "unknown_world", f"World '{world_id}' does not exist."
                    ))
                else:
                    canon_by_name = {
                        self._normalise(c.name): c
                        for c in continuity_store.characters_in_world(world_id)
                    }
                    for blueprint in episode.characters:
                        canonical = canon_by_name.get(self._normalise(blueprint.name))
                        if canonical is None:
                            continue
                        comparisons = (
                            ("role", blueprint.role, canonical.role),
                            ("appearance", blueprint.visual_identity, canonical.appearance),
                            ("personality", blueprint.personality, canonical.personality),
                            ("voice_identity", blueprint.voice_notes, canonical.voice_identity),
                            ("backstory", blueprint.backstory, canonical.backstory),
                        )
                        for field_name, proposed, established in comparisons:
                            if proposed != established:
                                issues.append(ValidationIssue(
                                    "canonical_character_mismatch",
                                    f"Character '{blueprint.name}' has a {field_name} mismatch with registered canon."
                                ))

        return ValidationReport(issues)
