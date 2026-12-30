import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APPROVED = ROOT / "stories" / "approved"
DRAFTS = ROOT / "output" / "drafts"

def main():
    stories = sorted(
        APPROVED.glob("*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True
    )

    if not stories:
        print("ERROR: No approved story found.")
        return

    story_file = stories[0]

    with story_file.open("r", encoding="utf-8-sig") as f:
        story = json.load(f)

    narration = story.get("narration", "").strip()

    if not re.search(r"[\u0B80-\u0BFF]", narration):
        print("ERROR: Latest approved story is not in Tamil.")
        print("Please check the story before generating audio.")
        return

    DRAFTS.mkdir(parents=True, exist_ok=True)

    output = DRAFTS / f"{story_file.stem}_narration.txt"
    output.write_text(narration, encoding="utf-8")

    print("\nTAMIL NARRATION READY")
    print("Story:", story["title"])
    print("Text file:", output)
    print("\nNarration:")
    print(narration)

if __name__ == "__main__":
    main()
