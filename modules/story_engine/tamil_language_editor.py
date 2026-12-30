import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROMPT_FILE = ROOT / "config" / "tamil_language_editor_prompt.txt"

REQUIRED_FIELDS = [
    "title", "hook", "narration",
    "ending", "concept", "visual_beats"
]

TAMIL_PATTERN = re.compile(r"[\u0B80-\u0BFF]")


def load_editor_prompt():
    if not PROMPT_FILE.exists():
        raise FileNotFoundError(f"Prompt not found: {PROMPT_FILE}")

    return PROMPT_FILE.read_text(encoding="utf-8-sig")


def build_review_request(story):
    if not isinstance(story, dict):
        raise ValueError("Story must be a JSON object.")

    prompt = load_editor_prompt()

    return (
        prompt
        + "\n\nSTORY TO REVIEW:\n"
        + json.dumps(story, ensure_ascii=False, indent=2)
    )


def validate_reviewed_story(story):
    errors = []

    if not isinstance(story, dict):
        return {"valid": False, "errors": ["Story must be a JSON object."]}

    for field in REQUIRED_FIELDS:
        if not story.get(field):
            errors.append(f"Missing or empty field: {field}")

    if errors:
        return {"valid": False, "errors": errors}

    for field in ["title", "hook", "narration", "ending"]:
        if not isinstance(story[field], str):
            errors.append(f"{field} must be text.")
        elif not TAMIL_PATTERN.search(story[field]):
            errors.append(f"{field} must contain Tamil script.")

    if not isinstance(story["visual_beats"], list):
        errors.append("visual_beats must be a list.")
    elif not story["visual_beats"]:
        errors.append("visual_beats cannot be empty.")

    if isinstance(story["narration"], str):
        if isinstance(story["hook"], str) and story["hook"] not in story["narration"]:
            errors.append("Hook must be an exact part of narration.")

        if isinstance(story["ending"], str) and story["ending"] not in story["narration"]:
            errors.append("Ending must be an exact part of narration.")

    return {
        "valid": len(errors) == 0,
        "errors": errors
    }
