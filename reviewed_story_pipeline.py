import json
from datetime import datetime
from pathlib import Path

from modules.story_engine.story_validator import validate_story
from modules.story_engine.tamil_language_editor import validate_reviewed_story
from modules.story_engine.originality_checker import check_originality

ROOT = Path(__file__).resolve().parent

REVIEWED_FILE = ROOT / "stories" / "generated" / "claude_story_reviewed.json"

# The original version of this revised story
ORIGINAL_FILE = "story_20261230_201558_717127.json"

APPROVED_DIR = ROOT / "stories" / "approved"
ARCHIVE_DIR = ROOT / "stories" / "archive"


def calculate_readiness(story):
    """Structural readiness score, not an AI judgement of horror quality."""
    score = 100
    notes = []

    if len(story.get("visual_beats", [])) < 4:
        score -= 10
        notes.append("Consider adding at least 4 visual beats.")

    if len(story.get("visual_beats", [])) > 8:
        score -= 5
        notes.append("Consider simplifying the visual beats.")

    if len(story.get("concept", "").split()) < 5:
        score -= 5
        notes.append("Concept description may need more detail.")

    return {
        "score": max(0, score),
        "notes": notes
    }


def process_reviewed_story():
    print("\n=== REVIEWED STORY APPROVAL PIPELINE ===")

    if not REVIEWED_FILE.exists():
        print("ERROR: Reviewed story file not found.")
        return

    if not (ARCHIVE_DIR / ORIGINAL_FILE).exists():
        print("ERROR: Original archived story not found.")
        print("Cannot safely exclude the original version.")
        return

    try:
        story = json.loads(
            REVIEWED_FILE.read_text(encoding="utf-8-sig")
        )
    except (json.JSONDecodeError, OSError) as error:
        print("ERROR reading reviewed story:", error)
        return

    print("Story:", story.get("title", "Untitled"))

    # 1. Reviewed-story structural validation
    reviewed_validation = validate_reviewed_story(story)

    if not reviewed_validation["valid"]:
        print("\nREVIEW VALIDATION FAILED:")
        for error in reviewed_validation["errors"]:
            print("-", error)
        return

    print("Tamil review structure: PASSED")

    # 2. General story validation
    validation = validate_story(story)

    if not validation["valid"]:
        print("\nSTORY VALIDATION FAILED:")
        for error in validation["errors"]:
            print("-", error)
        return

    print("Story validation: PASSED")

    # 3. Originality check, excluding only its own original
    originality = check_originality(
        story,
        exclude_file=ORIGINAL_FILE
    )

    print("\nOriginality:", originality["message"])
    print("Similarity:", originality["similarity"])

    if not originality["originality_check"]:
        print("APPROVAL BLOCKED: Similarity review required.")
        return

    # 4. Structural readiness assessment
    readiness = calculate_readiness(story)

    print("\n=== STRUCTURAL READINESS ===")
    print("Score:", str(readiness["score"]) + "/100")

    for note in readiness["notes"]:
        print("-", note)

    if readiness["score"] < 85:
        print("APPROVAL BLOCKED: Readiness score below 85.")
        return

    # 5. Human review
    print("\n=== HUMAN REVIEW ===")
    print("Please listen to/read the story before approving.")
    print("Check Tamil naturalness, suspense, originality and ending.")

    decision = input("\nApprove this story? (yes/no): ").strip().lower()

    if decision != "yes":
        print("Story NOT approved. No files were saved.")
        return

    # 6. Save reviewed story
    APPROVED_DIR.mkdir(parents=True, exist_ok=True)
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)

    filename = datetime.now().strftime(
        "story_%Y%m%d_%H%M%S_%f.json"
    )

    approved_path = APPROVED_DIR / filename
    archive_path = ARCHIVE_DIR / filename

    content = json.dumps(story, ensure_ascii=False, indent=4)

    approved_path.write_text(content, encoding="utf-8")
    archive_path.write_text(content, encoding="utf-8")

    print("\nSUCCESS: Reviewed story approved and saved.")
    print("Approved:", approved_path)
    print("Archived:", archive_path)


if __name__ == "__main__":
    process_reviewed_story()
