import asyncio
import json
from pathlib import Path

from modules.voice_engine.voice_generator import generate_voice

ROOT = Path(__file__).resolve().parent

STORY_FILE = ROOT / "stories" / "generated" / "claude_story_reviewed.json"
OUTPUT_FILE = ROOT / "assets" / "audio" / "rendu_muzham_poo_preview.mp3"


async def main():
    if not STORY_FILE.exists():
        print("ERROR: Reviewed story not found.")
        return

    story = json.loads(STORY_FILE.read_text(encoding="utf-8-sig"))
    narration = story.get("narration", "").strip()

    if not narration:
        print("ERROR: Narration is empty.")
        return

    print("Story:", story["title"])
    print("Voice: Tamil female - ta-IN-PallaviNeural")
    print("Generating preview...")

    result = await generate_voice(narration, OUTPUT_FILE)

    print("\nPREVIEW GENERATED!")
    print("Audio:", result)


if __name__ == "__main__":
    asyncio.run(main())
