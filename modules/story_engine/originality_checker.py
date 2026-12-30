import json
import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE_DIR = ROOT / "stories" / "archive"


def normalize(text):
    text = unicodedata.normalize("NFC", str(text)).lower()
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def check_originality(story, threshold=0.72, exclude_file=None):
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)

    new_text = normalize(
        story.get("title", "") + " " + story.get("narration", "")
    )

    if not new_text:
        return {
            "originality_check": False,
            "similarity": 0,
            "similar_to": None,
            "message": "Story has no content to compare."
        }

    highest_similarity = 0
    similar_file = None

    for file_path in ARCHIVE_DIR.glob("*.json"):
        if exclude_file and file_path.name == Path(exclude_file).name:
            continue

        try:
            with file_path.open("r", encoding="utf-8-sig") as file:
                old_story = json.load(file)

            old_text = normalize(
                old_story.get("title", "") + " " +
                old_story.get("narration", "")
            )

            similarity = SequenceMatcher(
                None, new_text, old_text
            ).ratio()

            if similarity > highest_similarity:
                highest_similarity = similarity
                similar_file = file_path.name

        except (json.JSONDecodeError, OSError):
            continue

    passed = highest_similarity < threshold

    return {
        "originality_check": passed,
        "similarity": round(highest_similarity, 3),
        "similar_to": similar_file,
        "message": (
            "No strong textual similarity detected."
            if passed else
            "Potentially similar story detected. Review before approval."
        )
    }
