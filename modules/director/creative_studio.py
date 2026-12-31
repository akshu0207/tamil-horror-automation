"""Creative Studio packaging for screenplay development and review.

The module produces structured editorial notes and continuity references. It
does not silently rewrite dialogue, declare canon, or claim semantic QA.
"""
from __future__ import annotations

from collections import Counter
from typing import Any

from modules.director.character_profiles import CharacterProfile
from modules.director.screenplay import Screenplay


def build_creative_studio_brief(
    screenplay: Screenplay,
    character_profile: CharacterProfile | None = None,
) -> dict[str, Any]:
    """Create scene cards, dialogue checks, character guardrails and suspense plan."""
    scene_cards: list[dict[str, Any]] = []
    speaker_counts: Counter[str] = Counter()
    delivery_counts: Counter[str] = Counter()
    all_dialogue: list[dict[str, str | int]] = []
    for scene in screenplay.scenes:
        lines = []
        for line in scene.dialogue:
            speaker_counts[line.character] += 1
            delivery_counts[line.delivery] += 1
            item = {"character": line.character, "text": line.text, "delivery": line.delivery}
            lines.append(item)
            all_dialogue.append({"scene": scene.number, **item})
        scene_cards.append({
            "scene_number": scene.number,
            "heading": scene.heading,
            "visual_action": scene.visual_action,
            "emotional_beat": scene.emotional_beat,
            "camera_direction": scene.camera_direction,
            "sound_cues": list(scene.sound_cues),
            "dialogue": lines,
            "editorial_review": [
                "Does the scene change the situation or reveal new information?",
                "Can the audience understand the action without explanatory dialogue?",
                "Does the emotional beat visibly evolve from the previous scene?",
            ],
        })

    profile = None
    if character_profile is not None:
        profile = {
            "character_id": character_profile.character_id,
            "canonical_name": character_profile.canonical_name,
            "romanized_name": character_profile.romanized_name,
            "nickname": character_profile.nickname,
            "age": character_profile.age,
            "visual_identity": dict(character_profile.visual_identity),
            "personality": dict(character_profile.personality),
            "performance_rules": list(character_profile.performance_rules),
            "story_rules": dict(character_profile.story_rules),
            "voice_direction": character_profile.language.get("voice_direction", ""),
            "dialogue_style": character_profile.language.get("dialogue_style", ""),
            "continuity_instruction": (
                "Keep identity, visual traits, voice and behaviour consistent. "
                "Any deliberate change must pass automated continuity checks before becoming canon."
            ),
        }

    tamil_lines = [line for line in all_dialogue if any("\u0b80" <= char <= "\u0bff" for char in str(line["text"]))]
    non_tamil_lines = [line for line in all_dialogue if line not in tamil_lines]
    return {
        "screenplay_id": screenplay.screenplay_id,
        "episode_id": screenplay.episode_id,
        "title": screenplay.title,
        "language": screenplay.language,
        "opening_hook": screenplay.hook,
        "scene_cards": scene_cards,
        "character_continuity_bible": profile,
        "dialogue_review": {
            "line_count": len(all_dialogue),
            "speaker_line_counts": dict(speaker_counts),
            "delivery_style_counts": dict(delivery_counts),
            "tamil_script_lines": len(tamil_lines),
            "other_script_or_mixed_lines": len(non_tamil_lines),
            "review_checklist": [
                "Read every line aloud for natural spoken Tamil and character-specific voice.",
                "Check colloquial phrasing, pronunciation, emotional subtext and unnecessary exposition.",
                "Confirm each speaker is intentional and every line advances character or story.",
                "Script detection is only a character-range check; it does not validate grammar or fluency.",
            ],
        },
        "suspense_and_serial_arc": {
            "opening_hook": screenplay.hook,
            "scene_order": [
                {"scene_number": scene.number, "focus": (
                    "opening and curiosity" if index == 0 else
                    "clue and escalation" if index < len(screenplay.scenes) - 2 else
                    "revelation or turning point" if index == len(screenplay.scenes) - 2 else
                    "consequence and audience question"
                )} for index, scene in enumerate(screenplay.scenes)
            ],
            "ending_bridge": screenplay.ending,
            "cliffhanger_review": (
                "Decide whether the ending creates a specific unanswered question "
                "that the next episode can pay off. Do not force a cliffhanger if "
                "it weakens this episode's resolution."
            ),
            "next_episode_questions": [
                "What new question does the audience carry forward?",
                "What established clue or character choice can the next episode pay off?",
                "What must remain unresolved, and what must be resolved now?",
            ],
        },
        "human_review_required": False,
        "limitations": [
            "This is an automated editorial planning brief; it does not itself rewrite dialogue.",
            "Tamil script detection is only a character-range check; it does not validate grammar, dialect, naturalness or pronunciation.",
            "Scene roles are suggested review lenses, not proof that the plot structure works.",
            "Character profile data is a continuity reference; it does not automatically update canon.",
        ],
    }
