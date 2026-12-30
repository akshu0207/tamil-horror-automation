import re

def validate_story(story):
    errors = []

    if not isinstance(story, dict):
        return {"valid": False, "errors": ["Story must be a dictionary."]}

    for field in ["title", "hook", "narration", "ending"]:
        if not story.get(field) or not str(story[field]).strip():
            errors.append(f"Missing or empty field: {field}")

    narration = story.get("narration", "")

    if isinstance(narration, str):
        words = re.findall(r"\S+", narration)
        if len(words) < 35:
            errors.append("Narration is too short.")

    return {"valid": len(errors) == 0, "errors": errors}


def estimate_duration(text, words_per_minute=130):
    words = len(re.findall(r"\S+", text))
    return round((words / words_per_minute) * 60, 1)
