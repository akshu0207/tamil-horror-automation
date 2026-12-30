import json
import re
from pathlib import Path

source = Path("stories/generated/claude_story_reviewed.json")
target = Path("stories/generated/rendu_muzham_poo_characters.json")

story = json.loads(source.read_text(encoding="utf-8-sig"))
data = json.loads(target.read_text(encoding="utf-8-sig"))

matches = list(re.finditer(r'"([^"]*)"', story["narration"]))

if len(matches) != 3:
    raise ValueError(f"Expected 3 quoted dialogues, found {len(matches)}")

full_segment = story["narration"][
    matches[1].end():matches[2].start()
].strip()

data["segments"][4]["text"] = full_segment

target.write_text(
    json.dumps(data, ensure_ascii=False, indent=2),
    encoding="utf-8"
)

print("Restored complete narrator segment.")
print(repr(data["segments"][4]["text"]))
print("Character count:", len(full_segment))
