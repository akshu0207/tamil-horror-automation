import pytest

from modules.director.core import DirectorCore, OfflineConceptProvider
from modules.director.memory import DirectorMemory
from modules.director.narrative_review import (
    NarrativeReviewEngine,
    NarrativeReviewReport,
    OfflineNarrativeReviewer,
)
from modules.director.screenplay import DialogueLine, Screenplay, ScreenplayScene


def make_pitch(tmp_path):
    return DirectorCore(
        DirectorMemory(tmp_path / "director.sqlite3"), OfflineConceptProvider()
    ).create_next_pitch()


def make_screenplay(pitch, *, repeated=False):
    beat = "Unease grows." if repeated else "The clue changes everything."
    action = "The lead studies a mark." if repeated else "The lead opens a sealed drawer."
    return Screenplay(
        episode_id=pitch.episode_id,
        title=pitch.title,
        genre=pitch.genre,
        language=pitch.language,
        hook="A strange mark appears where none existed before.",
        ending="The lead discovers the cause and makes a difficult choice.",
        scenes=[
            ScreenplayScene(
                number=1, heading="INT. ROOM - NIGHT", visual_action=action,
                emotional_beat=beat, camera_direction="Slow push-in",
                dialogue=[DialogueLine(pitch.characters[0].name, "What is this?")],
            ),
            ScreenplayScene(
                number=2, heading="INT. ROOM - LATER", visual_action=action,
                emotional_beat=beat, camera_direction="Slow push-in",
                dialogue=[DialogueLine(pitch.characters[0].name, "I need an answer.")],
            ),
            ScreenplayScene(
                number=3, heading="EXT. STREET - DAWN", visual_action="The lead steps outside.",
                emotional_beat="Resolve replaces fear.", camera_direction="Wide pull-back",
                dialogue=[DialogueLine(pitch.characters[0].name, "Now I know.")],
            ),
            ScreenplayScene(
                number=4, heading="INT. ARCHIVE - DAY", visual_action="A new clue is uncovered.",
                emotional_beat="Curiosity returns.", camera_direction="Close-up",
                dialogue=[DialogueLine(pitch.characters[0].name, "This is not over.")],
            ),
        ],
    )


def test_offline_reviewer_returns_report_for_screenplay(tmp_path):
    pitch = make_pitch(tmp_path)
    screenplay = make_screenplay(pitch)
    report = NarrativeReviewEngine().review(pitch, screenplay)
    assert report.screenplay_id == screenplay.screenplay_id
    assert report.reviewer == "offline-heuristic"
    assert report.passed
    assert 0 <= report.score <= 100


def test_reviewer_flags_repeated_emotional_beats_and_actions(tmp_path):
    pitch = make_pitch(tmp_path)
    report = OfflineNarrativeReviewer().review(
        pitch, make_screenplay(pitch, repeated=True)
    )
    codes = {finding.code for finding in report.findings}
    assert "repeated_emotional_beats" in codes
    assert "repeated_visual_actions" in codes


def test_reviewer_flags_same_camera_direction_for_all_scenes(tmp_path):
    pitch = make_pitch(tmp_path)
    screenplay = make_screenplay(pitch)
    repeated_camera_scenes = [
        ScreenplayScene(
            number=scene.number, heading=scene.heading,
            visual_action=scene.visual_action, emotional_beat=scene.emotional_beat,
            camera_direction="Static wide shot", sound_cues=scene.sound_cues,
            dialogue=scene.dialogue,
        )
        for scene in screenplay.scenes
    ]
    repeated_camera_screenplay = Screenplay(
        episode_id=screenplay.episode_id, title=screenplay.title,
        genre=screenplay.genre, language=screenplay.language,
        hook=screenplay.hook, ending=screenplay.ending,
        scenes=repeated_camera_scenes,
    )
    report = OfflineNarrativeReviewer().review(pitch, repeated_camera_screenplay)
    assert any(f.code == "single_camera_pattern" for f in report.findings)


def test_reviewer_rejects_screenplay_from_different_episode(tmp_path):
    pitch = make_pitch(tmp_path)
    screenplay = make_screenplay(pitch)
    other = make_pitch(tmp_path)
    with pytest.raises(ValueError, match="different episode"):
        NarrativeReviewEngine().review(other, screenplay)


def test_engine_rejects_report_for_different_screenplay(tmp_path):
    pitch = make_pitch(tmp_path)
    screenplay = make_screenplay(pitch)

    class WrongReportReviewer:
        def review(self, episode, screenplay):
            return NarrativeReviewReport(screenplay_id="not-the-requested-screenplay")

    with pytest.raises(ValueError, match="different screenplay"):
        NarrativeReviewEngine(WrongReportReviewer()).review(pitch, screenplay)


def test_report_score_deducts_for_findings(tmp_path):
    pitch = make_pitch(tmp_path)
    report = OfflineNarrativeReviewer().review(
        pitch, make_screenplay(pitch, repeated=True)
    )
    assert report.score < 100
    assert report.warnings
    assert report.blockers == []
