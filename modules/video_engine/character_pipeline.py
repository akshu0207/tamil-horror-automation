"""Asset-first validation for cinematic 3D anime character production.

This module deliberately does not manufacture a character from primitive meshes.
It validates authored Blender character assets and their production contract before
they enter the Director's reusable character library.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


REQUIRED_MESH_ROLES = {"body", "face", "hair", "clothing"}
REQUIRED_ACTIONS = {"idle", "walk", "turn", "talk", "reaction"}
REQUIRED_FACE_CONTROLS = {"blink", "eye_look", "brow", "mouth_open", "mouth_smile"}


@dataclass(frozen=True)
class AnimeCharacterSpec:
    """Stable visual direction attached to a fictional character identity."""

    character_id: str
    display_name: str
    style: str = "original_cinematic_anime_3d"
    silhouette: str = ""
    face_design: str = ""
    hair_design: str = ""
    costume_design: str = ""
    palette: tuple[str, ...] = ()
    forbidden_references: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in ("character_id", "display_name", "style"):
            if not getattr(self, name).strip():
                raise ValueError(f"{name} cannot be empty.")
        if self.style != "original_cinematic_anime_3d":
            raise ValueError("Unsupported character art direction.")
        if not self.palette:
            raise ValueError("Character palette must contain at least one colour.")
        if not all(item.strip() for item in self.palette):
            raise ValueError("Palette entries cannot be empty.")


@dataclass(frozen=True)
class CharacterAssetManifest:
    """Manifest describing one authored .blend character asset."""

    character_id: str
    blend_file: str
    mesh_roles: tuple[str, ...]
    armature_name: str
    facial_controls: tuple[str, ...]
    actions: tuple[str, ...]
    material_slots: tuple[str, ...]
    texture_memory_mb: int = 0
    polygon_budget: int = 35000
    provenance: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.character_id.strip() or not self.blend_file.strip():
            raise ValueError("Character ID and Blender file are required.")
        if self.texture_memory_mb < 0 or self.polygon_budget < 1:
            raise ValueError("Character resource budgets must be positive.")
        if not self.armature_name.strip():
            raise ValueError("A named character armature is required.")


@dataclass(frozen=True)
class CharacterValidationReport:
    ready: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    character_id: str


class CharacterAssetValidator:
    """Fail-closed structural checks; does not judge visual quality or legal rights."""

    def validate(
        self,
        spec: AnimeCharacterSpec,
        manifest: CharacterAssetManifest,
        *,
        base_directory: str | Path = ".",
        max_texture_memory_mb: int = 512,
        max_polygon_budget: int = 35000,
    ) -> CharacterValidationReport:
        errors: list[str] = []
        warnings: list[str] = []
        if spec.character_id != manifest.character_id:
            errors.append("Character spec and asset manifest IDs do not match.")

        missing_meshes = REQUIRED_MESH_ROLES - set(manifest.mesh_roles)
        if missing_meshes:
            errors.append("Missing mesh roles: " + ", ".join(sorted(missing_meshes)))

        missing_controls = REQUIRED_FACE_CONTROLS - set(manifest.facial_controls)
        if missing_controls:
            errors.append("Missing facial controls: " + ", ".join(sorted(missing_controls)))

        missing_actions = REQUIRED_ACTIONS - set(manifest.actions)
        if missing_actions:
            errors.append("Missing animation actions: " + ", ".join(sorted(missing_actions)))

        if not manifest.material_slots:
            errors.append("At least one authored material slot is required.")
        if manifest.texture_memory_mb > max_texture_memory_mb:
            errors.append(
                f"Texture memory budget exceeded: {manifest.texture_memory_mb} MB "
                f"(limit {max_texture_memory_mb} MB)."
            )
        if manifest.polygon_budget > max_polygon_budget:
            errors.append(
                f"Polygon budget exceeded: {manifest.polygon_budget} "
                f"(limit {max_polygon_budget})."
            )

        blend_path = Path(manifest.blend_file).expanduser()
        resolved = blend_path if blend_path.is_absolute() else Path(base_directory) / blend_path
        if not resolved.is_file():
            errors.append(f"Blender character file does not exist: {resolved}")

        rights = manifest.provenance
        required_rights = {"source", "creator", "license", "originality_review"}
        missing_rights = required_rights - set(rights)
        if missing_rights:
            errors.append("Missing provenance fields: " + ", ".join(sorted(missing_rights)))
        elif rights.get("originality_review") != "passed":
            errors.append("Character originality review has not passed.")
        elif not all(str(rights.get(key, "")).strip() for key in required_rights):
            errors.append("Character provenance contains empty fields.")

        if not spec.forbidden_references:
            warnings.append(
                "No explicit forbidden-reference list supplied; originality review still needs human review."
            )
        warnings.append(
            "Structural validation cannot verify mesh deformation, visual quality, animation quality, "
            "global uniqueness, ownership, or licence terms."
        )
        return CharacterValidationReport(
            ready=not errors,
            errors=tuple(errors),
            warnings=tuple(warnings),
            character_id=spec.character_id,
        )


def write_character_manifest(
    manifest: CharacterAssetManifest, destination: str | Path
) -> Path:
    """Write a reviewable JSON manifest next to an authored Blender asset."""
    target = Path(destination).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(asdict(manifest), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target
