import json
from pathlib import Path

p = Path("stories/generated/rendu_muzham_poo_characters.json")
data = json.loads(p.read_text(encoding="utf-8"))

text = data["segments"][4]["text"]

# Unicode representation of the exact intended sentence.
correct = (
    "\u0b85\u0ba4\u0bc1\u0bb2 "
    "\u0ba8\u0bc0\u0bb3\u0ba8\u0bc0\u0bb3\u0bae\u0bbe "
    "\u0ba8\u0bb0\u0bc8\u0bae\u0bc1\u0b9f\u0bbf."
)

# Replace the damaged portion between "???" and "????."
start = text.find("\u0b85\u0ba4\u0bc1\u0bb2")
end_marker = "\u0ba8\u0bb0\u0bc8\u0bae\u0bc1\u0b9f\u0bbf."
end = text.find(end_marker, start)

if start < 0 or end < 0:
    raise ValueError("Could not locate damaged sentence.")

end += len(end_marker)
text = text[:start] + correct + text[end:]

data["segments"][4]["text"] = text
p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

print("Repair complete:")
print(repr(text))
