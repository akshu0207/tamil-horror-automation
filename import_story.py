
import json
from pathlib import Path

from modules.story_engine.story_pipeline import process_story

ROOT = Path(__file__).resolve().parent
STORY_FILE = ROOT / "stories" / "generated" / "claude_story.json"


def main():
    if not STORY_FILE.exists():
        print("ERROR: Claude story JSON not found.")
        return

    try:
        with STORY_FILE.open("r", encoding="utf-8-sig") as file:
            story = json.load(file)
    except json.JSONDecodeError as error:
        print(f"Invalid JSON: {error}")
        return

    print("\n=== CLAUDE STORY IMPORTER ===")
    print("Title:", story.get("title", "Untitled"))

    result = process_story(story)

    print("\n=== PROCESSING RESULT ===")
    print(json.dumps(result, ensure_ascii=False, indent=4))


if __name__ == "__main__":
    main()
