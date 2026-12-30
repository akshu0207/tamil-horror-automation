import asyncio
import json
from pathlib import Path

from modules.voice_engine.voice_generator import generate_voice

ROOT = Path(__file__).resolve().parent
APPROVED_DIR = ROOT / "stories" / "approved"
AUDIO_DIR = ROOT / "assets" / "audio"

async def main():
    stories = sorted(
        APPROVED_DIR.glob("*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True
    )

    if not stories:
        print("No approved stories found.")
        return

    story_file = stories[0]

    with story_file.open("r", encoding="utf-8-sig") as file:
        story = json.load(file)

    narration = story.get("narration", "")

    if not narration.strip():
        print("Story narration is empty.")
        return

    output_file = AUDIO_DIR / f"{story_file.stem}.mp3"

    print("Story:", story.get("title", "Untitled"))
    print("Generating Tamil female narration...")

    result = await generate_voice(narration, output_file)

    print("Audio generated successfully!")
    print("Saved at:", result)


if __name__ == "__main__":
    asyncio.run(main())
