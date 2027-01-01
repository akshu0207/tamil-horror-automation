from modules.director.visual_benchmark import extract_benchmark_frames


def test_missing_benchmark_video_is_reported_without_failing(tmp_path):
    report = extract_benchmark_frames(
        tmp_path / "missing.mp4",
        tmp_path / "frames",
    )
    assert report.status == "missing_video"
    assert report.frame_paths == ()


def test_invalid_timestamps_are_rejected(tmp_path):
    import pytest

    video = tmp_path / "clip.mp4"
    video.write_bytes(b"placeholder")
    with pytest.raises(ValueError, match="non-negative"):
        extract_benchmark_frames(
            video,
            tmp_path / "frames",
            timestamps=(0.0, -1.0),
            ffmpeg_path="ffmpeg",
        )


def test_ffmpeg_failure_is_reported_not_silently_ignored(tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"not a real video")
    report = extract_benchmark_frames(
        video,
        tmp_path / "frames",
        timestamps=(0.5,),
        ffmpeg_path="definitely-not-a-real-ffmpeg-command",
    )
    assert report.status == "extraction_failed"
    assert report.frame_paths == ()
