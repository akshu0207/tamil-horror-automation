import json
from datetime import datetime
from pathlib import Path

from modules.story_engine.story_validator import validate_story
from modules.story_engine.originality_checker import check_originality

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE_DIR = ROOT / "stories" / "archive"
APPROVED_DIR = ROOT / "stories" / "approved"


def process_story(story):
    print("\n=== STORY PROCESSING ===")

    # 1. Validate story structure and length
    validation = validate_story(story)

    if not validation["valid"]:
        return {
            "approved": False,
            "stage": "validation",
            "errors": validation["errors"]
        }

    print("Validation: PASSED")

    # 2. Check similarity against archived stories
    originality = check_originality(story)

    if not originality["originality_check"]:
        return {
            "approved": False,
            "stage": "originality",
            "originality": originality
        }

    print("Originality check: PASSED")

    # 3. Save approved story
    APPROVED_DIR.mkdir(parents=True, exist_ok=True)
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)

    filename = datetime.now().strftime("story_%Y%m%d_%H%M%S_%f.json")
    approved_path = APPROVED_DIR / filename
    archive_path = ARCHIVE_DIR / filename

    with approved_path.open("w", encoding="utf-8") as file:
        json.dump(story, file, ensure_ascii=False, indent=4)

    with archive_path.open("w", encoding="utf-8") as file:
        json.dump(story, file, ensure_ascii=False, indent=4)

    print("Story saved successfully.")

    return {
        "approved": True,
        "stage": "complete",
        "saved_file": str(approved_path),
        "originality": originality
    }
