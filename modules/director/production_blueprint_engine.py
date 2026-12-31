"""Convert screenplay and direction artefacts into an asset-aware production plan."""
from __future__ import annotations

from modules.director.direction_engine import DirectionPlanValidator
from modules.director.models import EpisodePitch
from modules.director.production_blueprint import (
    AssetRequirement, DialogueCue, ProductionBlueprint, ProductionScene, ProductionShot,
)
from modules.director.scene_direction import DirectionPlan
from modules.director.screenplay import Screenplay


class ProductionBlueprintEngine:
    """Builds a render-independent plan; it does not generate or license media."""

    def create(
        self, episode: EpisodePitch, screenplay: Screenplay, direction: DirectionPlan
    ) -> ProductionBlueprint:
        if screenplay.episode_id != episode.episode_id:
            raise ValueError("Cannot blueprint a screenplay belonging to a different episode.")
        errors = DirectionPlanValidator().validate(episode, screenplay, direction)
        if errors:
            raise ValueError("Cannot blueprint an invalid direction plan: " + "; ".join(errors))

        characters = {character.name.casefold(): character for character in episode.characters}
        requirements: list[AssetRequirement] = []
        scenes: list[ProductionScene] = []
        for directed_scene, scripted_scene in zip(direction.scenes, screenplay.scenes):
            background_key = f"scene-{scripted_scene.number:03d}-environment"
            requirements.append(AssetRequirement(
                background_key, "environment_visual",
                f"Original environment visual for: {directed_scene.location}",
            ))
            character_keys: dict[str, str] = {}
            for performance in directed_scene.performances:
                character = characters[performance.character.casefold()]
                key = f"character-{character.character_id}-visual"
                character_keys[performance.character.casefold()] = key
                if not any(item.asset_key == key for item in requirements):
                    requirements.append(AssetRequirement(
                        key, "character_visual",
                        f"Consistent original visual identity for {character.name}: {character.visual_identity}",
                        character_id=character.character_id,
                    ))

            shots = [
                ProductionShot(
                    shot_number=shot.number,
                    duration_seconds=shot.duration_seconds,
                    shot_type=shot.shot_type,
                    framing=shot.framing,
                    camera_movement=shot.camera_movement,
                    visual_asset_keys=[background_key, *[
                        character_keys[name.casefold()]
                        for name in character_keys
                    ]],
                )
                for shot in directed_scene.shots
            ]
            dialogue = []
            for index, line in enumerate(scripted_scene.dialogue, start=1):
                dialogue.append(DialogueCue(index, line.character, line.text, line.delivery))
                requirements.append(AssetRequirement(
                    f"scene-{scripted_scene.number:03d}-dialogue-{index:03d}",
                    "dialogue_voice",
                    f"Original voice recording for {line.character}: {line.text}",
                    character_id=characters[line.character.casefold()].character_id,
                ))
            for index, cue in enumerate(directed_scene.sound_design, start=1):
                requirements.append(AssetRequirement(
                    f"scene-{scripted_scene.number:03d}-sound-{index:03d}",
                    "sound_effect",
                    f"Sound design asset for scene {scripted_scene.number}: {cue}",
                ))
            scenes.append(ProductionScene(
                scene_number=scripted_scene.number,
                shots=shots,
                dialogue=dialogue,
                sound_cues=list(directed_scene.sound_design),
                transition_out=directed_scene.transition_out,
            ))

        return ProductionBlueprint(
            episode_id=episode.episode_id,
            screenplay_id=screenplay.screenplay_id,
            direction_plan_id=direction.plan_id,
            scenes=scenes,
            asset_requirements=requirements,
        )
