import json

p = "stories/generated/claude_story_reviewed.json"

with open(p, encoding="utf-8-sig") as f:
    story = json.load(f)

text = story["narration"]

# Locate the Tamil phrase "????" using Unicode escapes
needle = "\u0ba8\u0bb0\u0bc8\u0bae\u0bc1\u0b9f\u0bbf"
pos = text.find(needle)

print("Phrase found:", pos >= 0)

if pos >= 0:
    start = max(0, pos - 35)
    section = text[start:pos + len(needle)]

    print("\nExact context:")
    print(repr(section))

    print("\nCharacter codes:")
    for ch in section:
        print(f"U+{ord(ch):04X}", repr(ch))
