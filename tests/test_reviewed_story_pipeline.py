import json

import reviewed_story_pipeline as pipeline


def sample_story():
    hook = "நன வடடல தனயக இரககறன."
    ending = "அநதக கரல மணடம எனன அழததத."

    narration = (
        hook + " " +
        ("அநத இரவ கதவ மதவக தறநதத. " * 15) +
        ending
    )

    return {
        "title": "இரவ கரல",
        "hook": hook,
        "narration": narration,
        "ending": ending,
        "concept": "A woman hears a mysterious voice inside her empty house.",
        "visual_beats": [
            "A woman standing alone.",
            "A door slowly opening.",
            "A dark hallway.",
            "A mysterious shadow."
        ]
    }


def setup_pipeline(tmp_path, monkeypatch, story=None):
    reviewed_file = tmp_path / "claude_story_reviewed.json"
    archive_dir = tmp_path / "archive"
    approved_dir = tmp_path / "approved"

    archive_dir.mkdir()

    original_file = archive_dir / pipeline.ORIGINAL_FILE
    original_file.write_text("{}", encoding="utf-8")

    if story is not None:
        reviewed_file.write_text(
            json.dumps(story, ensure_ascii=False),
            encoding="utf-8"
        )

    monkeypatch.setattr(pipeline, "REVIEWED_FILE", reviewed_file)
    monkeypatch.setattr(pipeline, "ARCHIVE_DIR", archive_dir)
    monkeypatch.setattr(pipeline, "APPROVED_DIR", approved_dir)

    monkeypatch.setattr(
        pipeline,
        "check_originality",
        lambda *args, **kwargs: {
            "originality_check": True,
            "similarity": 0.01,
            "similar_to": None,
            "message": "No strong textual similarity detected."
        }
    )

    return reviewed_file, archive_dir, approved_dir


def test_missing_reviewed_story(tmp_path, monkeypatch, capsys):
    setup_pipeline(tmp_path, monkeypatch)

    pipeline.process_reviewed_story()

    assert "Reviewed story file not found" in capsys.readouterr().out


def test_invalid_reviewed_story(tmp_path, monkeypatch, capsys):
    story = sample_story()
    story["hook"] = "வற தடககம."

    setup_pipeline(tmp_path, monkeypatch, story)

    pipeline.process_reviewed_story()

    output = capsys.readouterr().out
    assert "REVIEW VALIDATION FAILED" in output


def test_duplicate_story_blocked(tmp_path, monkeypatch, capsys):
    story = sample_story()
    setup_pipeline(tmp_path, monkeypatch, story)

    monkeypatch.setattr(
        pipeline,
        "check_originality",
        lambda *args, **kwargs: {
            "originality_check": False,
            "similarity": 0.95,
            "similar_to": "duplicate.json",
            "message": "Potentially similar story detected."
        }
    )

    pipeline.process_reviewed_story()

    output = capsys.readouterr().out
    assert "APPROVAL BLOCKED" in output


def test_rejected_story_not_saved(tmp_path, monkeypatch, capsys):
    story = sample_story()
    _, _, approved_dir = setup_pipeline(tmp_path, monkeypatch, story)

    monkeypatch.setattr("builtins.input", lambda _: "no")

    pipeline.process_reviewed_story()

    output = capsys.readouterr().out

    assert "Story NOT approved" in output
    assert not approved_dir.exists()


def test_approved_story_saved(tmp_path, monkeypatch, capsys):
    story = sample_story()
    _, archive_dir, approved_dir = setup_pipeline(
        tmp_path, monkeypatch, story
    )

    monkeypatch.setattr("builtins.input", lambda _: "yes")

    pipeline.process_reviewed_story()

    output = capsys.readouterr().out

    approved_files = list(approved_dir.glob("*.json"))
    archived_files = [
        file for file in archive_dir.glob("*.json")
        if file.name != pipeline.ORIGINAL_FILE
    ]

    assert "SUCCESS: Reviewed story approved and saved." in output
    assert len(approved_files) == 1
    assert len(archived_files) == 1

    saved_story = json.loads(
        approved_files[0].read_text(encoding="utf-8")
    )

    assert saved_story["title"] == story["title"]
