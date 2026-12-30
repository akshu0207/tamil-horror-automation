import json
from pathlib import Path

from modules.story_engine.tamil_language_editor import validate_reviewed_story

ROOT = Path(__file__).resolve().parent
STORY_FILE = ROOT / "stories" / "generated" / "claude_story_reviewed.json"


def main():
    if not STORY_FILE.exists():
        print("ERROR: Reviewed story file not found.")
        return

    try:
        raw = STORY_FILE.read_text(encoding="utf-8-sig").strip()

        if raw.startswith("```"):
            raw = raw.replace("```json", "", 1)
            raw = raw.rsplit("```", 1)[0].strip()

        story = json.loads(raw)

    except json.JSONDecodeError as error:
        print("INVALID JSON:", error)
        return

    result = validate_reviewed_story(story)

    print("\n=== CLAUDE REVIEW VALIDATION ===")
    print("Story:", story.get("title", "Untitled"))
    print("Valid:", result["valid"])

    for error in result["errors"]:
        print("ERROR:", error)

    if result["valid"]:
        print("\nCLAUDE REVIEW PASSED STRUCTURAL VALIDATION.")


if __name__ == "__main__":
    main()
