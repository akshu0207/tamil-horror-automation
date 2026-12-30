import json
import re

with open("stories/generated/claude_story_reviewed.json", encoding="utf-8-sig") as f:
    story = json.load(f)

with open("stories/generated/rendu_muzham_poo_characters.json", encoding="utf-8-sig") as f:
    data = json.load(f)

narration = story["narration"]
matches = list(re.finditer(r'"([^"]*)"', narration))

print("Original story quote count:", len(matches))

if len(matches) >= 3:
    original_segment = narration[matches[1].end():matches[2].start()].strip()
    print("\nORIGINAL SEGMENT:")
    print(repr(original_segment))
else:
    print("Could not identify dialogue boundaries.")

print("\nCURRENT SEGMENT:")
print(repr(data["segments"][4]["text"]))
