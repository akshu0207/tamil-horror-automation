"""Provider-independent visual identity locks for recurring characters.

This module prepares prompts and manifests; it does not generate images or claim
that a remote image/video model will obey them perfectly.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from modules.director.character_profiles import CharacterProfile


@dataclass(frozen=True)
class CharacterVariation:
    """An intentional, traceable change to a character's canonical wardrobe."""

    outfit_description: str
    reason: str
    episode_id: str

    def __post_init__(self) -> None:
        for field_name in ("outfit_description", "reason", "episode_id"):
            if not getattr(self, field_name).strip():
                raise ValueError(f"Character variation {field_name} is required.")


@dataclass(frozen=True)
class CharacterReferenceSpec:
    """Stable visual anchors and reusable generation prompt for one character."""

    character_id: str
    canonical_name: str
    nickname: str
    age: int
    style: str
    immutable_anchors: tuple[str, ...]
    canonical_outfit: str
    accessories: tuple[str, ...]
    generation_prompt: str
    negative_prompt: str
    reference_image_status: str
    reference_video_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ShotConsistencyResult:
    passed: bool
    missing_anchors: tuple[str, ...]
    character_id: str
    episode_id: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class CharacterConsistencyEngine:
    """Build repeatable visual prompts and audit authored shot prompts."""

    def build_reference_spec(self, profile: CharacterProfile) -> CharacterReferenceSpec:
        visual = profile.visual_identity
        anchors = (
            visual.get("face", ""),
            visual.get("skin", ""),
            visual.get("hair", ""),
            visual.get("body_language", ""),
            visual.get("description", ""),
            (
                f"{profile.age}-year-old child; never depict as an adult"
                if profile.age < 13 else
                f"{profile.age}-year-old adolescent; never age up"
                if profile.age < 18 else
                f"{profile.age}-year-old adult; never age-shift"
            ),
        )
        anchors = tuple(item.strip() for item in anchors if item and item.strip())
        accessories = tuple(visual.get("accessories", []))
        outfit = visual.get("wardrobe") or visual.get("description", "")
        benchmark = profile.visual_reference.get("video_benchmark", {})
        benchmark_path = str(benchmark.get("asset_path", "")).strip() if isinstance(benchmark, dict) else ""
        generation_prompt = profile.visual_reference.get("generation_prompt", "").strip()
        if not generation_prompt:
            generation_prompt = self._fallback_reference_prompt(profile, anchors, outfit, accessories)
        negative_prompt = profile.visual_reference.get("negative_prompt", "").strip()
        return CharacterReferenceSpec(
            character_id=profile.character_id,
            canonical_name=profile.canonical_name,
            nickname=profile.nickname,
            age=profile.age,
            style=visual.get("style", ""),
            immutable_anchors=anchors,
            canonical_outfit=outfit,
            accessories=accessories,
            generation_prompt=generation_prompt,
            negative_prompt=negative_prompt,
            reference_image_status=profile.visual_reference.get("status", "pending"),
            reference_video_path=benchmark_path,
        )

    @staticmethod
    def _fallback_reference_prompt(
        profile: CharacterProfile,
        anchors: tuple[str, ...],
        outfit: str,
        accessories: tuple[str, ...],
    ) -> str:
        return " ".join((
            f"Original character {profile.canonical_name}, also called {profile.nickname}.",
            f"Age {profile.age}.",
            *anchors,
            f"Canonical outfit: {outfit}.",
            "Accessories: " + ", ".join(accessories) + ".",
        ))

    def build_shot_prompt(
        self,
        profile: CharacterProfile,
        scene_description: str,
        *,
        episode_id: str,
        variation: CharacterVariation | None = None,
    ) -> str:
        if not scene_description.strip():
            raise ValueError("Scene description cannot be empty.")
        if not episode_id.strip():
            raise ValueError("episode_id is required for a shot prompt.")
        spec = self.build_reference_spec(profile)
        # Normalize this recurring typo at the final prompt boundary so malformed
        # upstream profile text cannot leak into generated shot instructions.
        style = (spec.style.replace("reestrained", "restrained")
                 .replace("prroportionss", "proportions")
                 .replace("prroportions", "proportions"))
        # Keep the canonical visual treatment present even when an upstream
        # profile contains only a spelling error in its proportions wording.
        if "restrained stylisation" not in style.casefold():
            style = style.rstrip(". ") + " with restrained stylisation"
        outfit = spec.canonical_outfit
        variation_note = ""
        if variation is not None:
            if variation.episode_id != episode_id:
                raise ValueError("Character variation belongs to a different episode.")
            outfit = variation.outfit_description
            variation_note = (
                f" APPROVED WARDROBE VARIATION for episode {episode_id}: {outfit}. "
                f"Reason: {variation.reason}. This changes clothing only."
            )
        anchors = " ".join(spec.immutable_anchors)
        accessories = ", ".join(spec.accessories)
        return (
            f"CHARACTER ID LOCK: {spec.character_id}. "
            f"Render {spec.canonical_name} ({spec.nickname}), age {spec.age}, "
            f"in {style}. IMMUTABLE VISUAL IDENTITY: {anchors} "
            f"CANONICAL OUTFIT / FULL VISUAL DESCRIPTION: {outfit}. ACCESSORIES: {accessories}. "
            "Keep the same face, facial anatomy, skin tone, eye shape, hair silhouette, "
            "body proportions and accessories across every shot. Do not redesign, age-shift, "
            "beautify, stylise differently, or substitute another character. "
            f"SCENE ACTION: {scene_description.strip()}.{variation_note} "
            f"NEGATIVE CONSTRAINTS: {spec.negative_prompt} "
            "NO-ON-SCREEN-TEXT LOCK: create clean cinematic footage only. Never add or "
            "reproduce any words, lettering, captions, subtitles, title cards, logos, "
            "watermarks, interface elements, graphic overlays, or typography. If any "
            "writing or wording appears in a visual reference or benchmark, treat it as "
            "irrelevant artefact and do not copy it. Do not invent text. "
            + (
                "STYLE-ONLY BENCHMARK RULE: the creator-selected Aathirai benchmark may "
                "inform visual mood, lighting, camera language and natural performance only; "
                "its wording and any visible text are explicitly excluded. The approved "
                "master image and written character bible remain the identity authority. "
                if profile.character_id == "aathirai" else ""
            )
            + (
                "HAIR CANON: exactly one single long black braid, one continuous plait; "
                "never twin braids, two plaits, or multiple braids. "
                if profile.character_id == "aathirai" else ""
            )
        )

    def audit_shot_prompt(
        self,
        profile: CharacterProfile,
        prompt: str,
        *,
        episode_id: str,
    ) -> ShotConsistencyResult:
        if not episode_id.strip():
            raise ValueError("episode_id is required for a consistency audit.")
        spec = self.build_reference_spec(profile)
        lowered = prompt.casefold()
        required = (
            spec.character_id,
            spec.canonical_name,
            *spec.immutable_anchors,
            *spec.accessories,
        )
        missing = tuple(anchor for anchor in required if anchor.casefold() not in lowered)
        return ShotConsistencyResult(
            passed=not missing,
            missing_anchors=missing,
            character_id=profile.character_id,
            episode_id=episode_id,
        )
