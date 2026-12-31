import unicodedata

from modules.director.tamil_integrity import (
    inspect_tamil_text,
    normalize_tamil_text,
    validate_tamil_dialogue,
)


def test_accepts_tamil_dialogue():
    result = validate_tamil_dialogue("இது என்ன?")
    assert result["valid"] is True
    assert result["issues"] == []


def test_rejects_replacement_character():
    result = validate_tamil_dialogue("இது\uFFFD என்ன?")
    assert result["valid"] is False
    assert any(issue["code"] == "unicode_replacement_character" for issue in result["issues"])


def test_rejects_common_mojibake():
    result = validate_tamil_dialogue("à®†à®¤")
    assert result["valid"] is False
    assert any(issue["code"] == "suspected_mojibake" for issue in result["issues"])


def test_requires_tamil_script():
    result = validate_tamil_dialogue("What is this?")
    assert result["valid"] is False
    assert any(issue["code"] == "missing_tamil_script" for issue in result["issues"])


def test_normalizes_to_unicode_nfc():
    decomposed = "கொ"
    normalized = normalize_tamil_text(decomposed)
    assert normalized == unicodedata.normalize("NFC", decomposed)
    assert normalize_tamil_text(normalized) == normalized


def test_non_nfc_is_warning_not_silent_mutation():
    issues = inspect_tamil_text("கொ")
    assert any(issue.code == "not_unicode_nfc" and issue.severity == "warning" for issue in issues)


def test_empty_dialogue_is_rejected():
    assert not validate_tamil_dialogue("   ")["valid"]
