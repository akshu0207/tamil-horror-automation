import json

p = "stories/generated/claude_story_reviewed.json"

with open(p, encoding="utf-8-sig") as f:
    story = json.load(f)

text = story["narration"]

for i, ch in enumerate(text):
    if ch == " ":
        j = i
        while j < len(text) and text[j] == " ":
            j += 1
        if j - i >= 3:
            print("Suspicious spaces:", j - i)
            print("Context:", repr(text[max(0, i-30):min(len(text), j+30)]))
