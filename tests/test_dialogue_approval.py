import json

import pytest

from modules.director.dialogue_approval import DialogueApprovalLedger
from modules.director.screenplay import DialogueLine, Screenplay, ScreenplayScene


def make_screenplay(text="இது என்ன?", language="ta"):
    return Screenplay(
        episode_id="episode-1", title="இரவு", genre="horror", language=language,
        hook="ஒரு கேள்வி", ending="புதிய மர்மம்",
        scenes=[ScreenplayScene(
            1, "உள். வீடு - இரவு", "கதவு திறக்கிறது", "பயம்", "நெருக்கக் காட்சி",
            dialogue=[DialogueLine("ஆதிரை", text), DialogueLine("நிலா", "யார் அங்கே?")],
        )],
        screenplay_id="screenplay-1",
    )


def test_review_packet_contains_per_line_pending_approvals_and_tamil_check(tmp_path):
    ledger = DialogueApprovalLedger(tmp_path / "approvals.json")
    path = ledger.save_review_packet(make_screenplay())
    packet = json.loads(path.read_text(encoding="utf-8"))
    assert packet["status"] == "pending_review"
    assert [line["line_id"] for line in packet["lines"]] == [
        "scene-001-line-001", "scene-001-line-002"
    ]
    assert all(line["approval"]["status"] == "pending" for line in packet["lines"])
    assert all(line["language_check"]["valid"] for line in packet["lines"])


def test_individual_approval_does_not_unlock_entire_screenplay(tmp_path):
    screenplay = make_screenplay()
    ledger = DialogueApprovalLedger(tmp_path / "approvals.json")
    ledger.save_review_packet(screenplay)
    packet = ledger.approve_line(
        "scene-001-line-001", reviewer="editor", screenplay=screenplay
    )
    assert packet["status"] == "partially_approved"
    assert not ledger.verify_locked(screenplay)


def test_approve_all_is_explicit_and_locks_exact_screenplay(tmp_path):
    screenplay = make_screenplay()
    ledger = DialogueApprovalLedger(tmp_path / "approvals.json")
    ledger.save_review_packet(screenplay)
    packet = ledger.approve_all(reviewer="Akshaya", screenplay=screenplay)
    assert packet["status"] == "approved_and_locked"
    assert ledger.verify_locked(screenplay)


def test_changed_dialogue_invalidates_approval(tmp_path):
    screenplay = make_screenplay()
    changed = make_screenplay("இது யார்?")
    ledger = DialogueApprovalLedger(tmp_path / "approvals.json")
    ledger.save_review_packet(screenplay)
    with pytest.raises(ValueError, match="changed after review"):
        ledger.approve_all(reviewer="editor", screenplay=changed)


def test_english_line_in_tamil_screenplay_cannot_be_approved(tmp_path):
    screenplay = make_screenplay("Who is there?")
    ledger = DialogueApprovalLedger(tmp_path / "approvals.json")
    ledger.save_review_packet(screenplay)
    with pytest.raises(ValueError, match="language integrity errors"):
        ledger.approve_all(reviewer="editor", screenplay=screenplay)


def test_reviewer_is_required(tmp_path):
    screenplay = make_screenplay()
    ledger = DialogueApprovalLedger(tmp_path / "approvals.json")
    ledger.save_review_packet(screenplay)
    with pytest.raises(ValueError, match="reviewer name"):
        ledger.approve_all(reviewer=" ", screenplay=screenplay)
