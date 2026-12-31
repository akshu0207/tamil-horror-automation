"""Scene-by-scene directing plan generation and deterministic validation."""
from __future__ import annotations

from typing import Protocol

from modules.director.models import EpisodePitch
from modules.director.scene_direction import (
    DirectionPlan, PerformanceCue, SceneDirection, ShotPlan,
)
from modules.director.screenplay import Screenplay


class DirectionProvider(Protocol):
    def direct(self, episode: EpisodePitch, screenplay: Screenplay) -> DirectionPlan:
        """Translate screenplay scenes into actionable production direction."""


class OfflineDirectionProvider:
    """Free, deterministic production scaffold; not an AI creative director."""

    def direct(self, episode: EpisodePitch, screenplay: Screenplay) -> DirectionPlan:
        scenes: list[SceneDirection] = []
        for scene in screenplay.scenes:
            speakers = list(dict.fromkeys(line.character for line in scene.dialogue))
            performances = [
                PerformanceCue(
                    character=name,
                    blocking=f"Remain in the scene's established space; orient toward the current story focus.",
                    gesture="Use a restrained, motivated gesture that supports the spoken line.",
                    facial_expression=scene.emotional_beat,
                    vocal_delivery=next(
                        (line.delivery for line in scene.dialogue if line.character == name),
                        "natural",
                    ),
                )
                for name in speakers
            ]
            scenes.append(SceneDirection(
                scene_number=scene.number,
                location=scene.heading,
                lighting="Motivated practical lighting consistent with the scene location and time.",
                atmosphere=scene.emotional_beat,
                shots=[
                    ShotPlan(
                        1, "establishing", "wide", "locked or gentle drift",
                        scene.heading, "Establish geography and the scene's visual baseline.",
                        3.0,
                    ),
                    ShotPlan(
                        2, "story beat", "medium to close-up", scene.camera_direction,
                        scene.visual_action, "Prioritise the action and the audience's reaction.",
                        4.0,
                    ),
                ],
                performances=performances,
                sound_design=list(scene.sound_cues),
                transition_out="Hold briefly on the final emotional beat, then cut.",
            ))
        return DirectionPlan(
            screenplay_id=screenplay.screenplay_id,
            episode_id=episode.episode_id,
            scenes=scenes,
        )


class DirectionPlanValidator:
    """Checks traceability and completeness, not cinematic quality."""

    def validate(self, episode: EpisodePitch, screenplay: Screenplay, plan: DirectionPlan) -> list[str]:
        errors: list[str] = []
        if plan.episode_id != episode.episode_id:
            errors.append("Direction plan references a different episode.")
        if plan.screenplay_id != screenplay.screenplay_id:
            errors.append("Direction plan references a different screenplay.")
        expected = [scene.number for scene in screenplay.scenes]
        actual = [scene.scene_number for scene in plan.scenes]
        if actual != expected:
            errors.append("Direction scenes must match screenplay scene numbers in order.")
        known = {character.name.casefold() for character in episode.characters}
        for scene in plan.scenes:
            for performance in scene.performances:
                if performance.character.casefold() not in known:
                    errors.append(
                        f"Performance references undeclared character '{performance.character}'."
                    )
            if [shot.number for shot in scene.shots] != list(range(1, len(scene.shots) + 1)):
                errors.append(f"Shot numbers must be sequential in directed scene {scene.scene_number}.")
        return errors


class SceneDirectionEngine:
    def __init__(self, provider: DirectionProvider | None = None) -> None:
        self.provider = provider or OfflineDirectionProvider()
        self.validator = DirectionPlanValidator()

    def create(self, episode: EpisodePitch, screenplay: Screenplay) -> DirectionPlan:
        if screenplay.episode_id != episode.episode_id:
            raise ValueError("Cannot direct a screenplay belonging to a different episode.")
        plan = self.provider.direct(episode, screenplay)
        errors = self.validator.validate(episode, screenplay, plan)
        if errors:
            raise ValueError("Direction plan validation failed: " + "; ".join(errors))
        return plan
