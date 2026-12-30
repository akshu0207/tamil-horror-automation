import json
from pathlib import Path

from modules.story_engine.tamil_language_editor import build_review_request

ROOT = Path(__file__).resolve().parent
GENERATED_DIR = ROOT / "stories" / "generated"
OUTPUT_DIR = ROOT / "output" / "drafts"


def main():
    stories = sorted(
        GENERATED_DIR.glob("*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True
    )

    if not stories:
        print("ERROR: No generated story found.")
        return

    story_file = stories[0]

    try:
        with story_file.open("r", encoding="utf-8-sig") as file:
            story = json.load(file)

        request = build_review_request(story)

    except (json.JSONDecodeError, ValueError, OSError) as error:
        print("ERROR:", error)
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    output_file = OUTPUT_DIR / "claude_tamil_review.txt"
    output_file.write_text(request, encoding="utf-8")

    print("\n=== CLAUDE TAMIL REVIEW PREPARATION ===")
    print("Story:", story.get("title", "Untitled"))
    print("Input:", story_file)
    print("Review request:", output_file)
    print("\nReady to submit to Claude.")


if __name__ == "__main__":
    main()
