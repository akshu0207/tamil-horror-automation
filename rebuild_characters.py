import json
import re
from pathlib import Path

source = Path("stories/generated/claude_story_reviewed.json")
output = Path("stories/generated/rendu_muzham_poo_characters.json")

story = json.loads(source.read_text(encoding="utf-8-sig"))
narration = story["narration"]

characters = [
    {
        "id": "narrator",
        "description": "Young woman living alone",
        "voice_profile": "young_woman",
        "emotion": "fear"
    },
    {
        "id": "flower_seller",
        "description": "Female flower seller",
        "voice_profile": "adult_female",
        "emotion": "casual"
    },
    {
        "id": "ghost",
        "description": "Elderly supernatural woman",
        "voice_profile": "elderly_female",
        "emotion": "calm_unsettling"
    }
]

segments = []
last = 0

matches = list(re.finditer(r'"([^"]*)"', narration))

for i, match in enumerate(matches):
    before = narration[last:match.start()].strip()
    if before:
        segments.append({
            "speaker": "narrator",
            "text": before,
            "emotion": "fear"
        })

    speaker, emotion = [
        ("narrator", "curious"),
        ("flower_seller", "casual"),
        ("ghost", "calm_unsettling")
    ][i] if i < 3 else ("narrator", "fear")

    segments.append({
        "speaker": speaker,
        "text": match.group(1).strip(),
        "emotion": emotion
    })

    last = match.end()

remaining = narration[last:].strip()
if remaining:
    segments.append({
        "speaker": "narrator",
        "text": remaining,
        "emotion": "fear"
    })

result = {
    "title": story["title"],
    "language": "ta",
    "characters": characters,
    "segments": segments
}

output.write_text(
    json.dumps(result, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

print("TITLE:", result["title"])
print("CHARACTERS:", len(characters))
print("SEGMENTS:", len(segments))
print("\nFIRST SEGMENT:", segments[0]["text"])
print("\nFILE CREATED:", output)
