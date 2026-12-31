"""Conservative similarity gate for the Director's own archived creative work.

This is an internal collision detector, not a global copyright search or legal
clearance. It deliberately flags close wording for human/retry review.
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher


def normalize(text: str) -> str:
    value = unicodedata.normalize("NFC", str(text)).casefold()
    value = re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def similarity(left: str, right: str) -> float:
    a, b = normalize(left), normalize(right)
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def audit_against_archive(
    candidate_text: str,
    archived_texts: dict[str, str],
    threshold: float = 0.68,
) -> dict:
    """Compare candidate text with known internal archive entries."""
    if not normalize(candidate_text):
        return {
            "passed": False, "highest_similarity": 0.0,
            "similar_to": None, "reason": "Candidate contains no comparable text.",
        }
    matches = [
        (similarity(candidate_text, archived), label)
        for label, archived in archived_texts.items()
    ]
    score, label = max(matches, default=(0.0, None))
    passed = score < threshold
    return {
        "passed": passed,
        "highest_similarity": round(score, 3),
        "similar_to": label if not passed else None,
        "reason": (
            "No strong textual collision found in the internal archive."
            if passed else
            "Potentially similar archived material found; reject or rewrite and review."
        ),
    }
