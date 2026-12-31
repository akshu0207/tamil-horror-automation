"""Deterministic Tamil text integrity checks for screenplay and dialogue assets.

These checks detect encoding damage and script mismatches. They do not claim
semantic grammar, dialect, or naturalness validation.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


TAMIL_RANGE = re.compile(r"[\u0B80-\u0BFF]")
MOJIBAKE_MARKERS = ("à®", "à¯", "â€", "Ã", "ï¿½")
REPLACEMENT_CHAR = "\uFFFD"


@dataclass(frozen=True)
class TamilTextIssue:
    code: str
    message: str
    severity: str = "error"


def normalize_tamil_text(value: str) -> str:
    """Return canonically normalized Unicode text without transliteration."""
    if not isinstance(value, str):
        raise TypeError("Tamil text must be a string.")
    return unicodedata.normalize("NFC", value)


def inspect_tamil_text(value: str, *, require_tamil: bool = True) -> list[TamilTextIssue]:
    """Inspect text for corruption and optional Tamil-script presence."""
    if not isinstance(value, str):
        return [TamilTextIssue("not_text", "Dialogue must be a text string.")]
    issues: list[TamilTextIssue] = []
    if not value.strip():
        return [TamilTextIssue("empty_text", "Dialogue cannot be empty.")]
    if "\x00" in value:
        issues.append(TamilTextIssue("nul_character", "Text contains a NUL character."))
    if REPLACEMENT_CHAR in value:
        issues.append(TamilTextIssue(
            "unicode_replacement_character",
            "Text contains the Unicode replacement character; source encoding may be damaged.",
        ))
    if any(marker in value for marker in MOJIBAKE_MARKERS):
        issues.append(TamilTextIssue(
            "suspected_mojibake", "Text contains common UTF-8 mojibake markers."
        ))
    if require_tamil and not TAMIL_RANGE.search(value):
        issues.append(TamilTextIssue(
            "missing_tamil_script", "Tamil dialogue must contain Tamil-script characters."
        ))
    if unicodedata.normalize("NFC", value) != value:
        issues.append(TamilTextIssue(
            "not_unicode_nfc",
            "Text is not Unicode NFC-normalized; normalize it before approval.",
            severity="warning",
        ))
    return issues


def validate_tamil_dialogue(value: str) -> dict[str, object]:
    """Return a JSON-friendly validation result for one Tamil dialogue line."""
    issues = inspect_tamil_text(value, require_tamil=True)
    return {
        "valid": not any(issue.severity == "error" for issue in issues),
        "issues": [
            {"code": issue.code, "message": issue.message, "severity": issue.severity}
            for issue in issues
        ],
        "normalized_text": normalize_tamil_text(value) if isinstance(value, str) else None,
    }
