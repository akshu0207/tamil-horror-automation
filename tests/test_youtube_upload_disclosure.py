from types import SimpleNamespace

from modules.production_manager.youtube_api import upload_approved_video


def test_upload_sets_synthetic_media_disclosure_and_defaults_private(tmp_path, monkeypatch):
    import sys
    import types

    video = tmp_path / "episode.mp4"
    video.write_bytes(b"fake mp4")
    captured = {}

    class MediaFileUpload:
        def __init__(self, filename, **kwargs):
            self.filename = filename
            self.kwargs = kwargs

    googleapiclient = types.ModuleType("googleapiclient")
    http = types.ModuleType("googleapiclient.http")
    http.MediaFileUpload = MediaFileUpload
    monkeypatch.setitem(sys.modules, "googleapiclient", googleapiclient)
    monkeypatch.setitem(sys.modules, "googleapiclient.http", http)

    class Request:
        def next_chunk(self):
            return None, {"id": "video123", "status": {"uploadStatus": "uploaded"}}

    class Videos:
        def insert(self, **kwargs):
            captured.update(kwargs)
            return Request()

    class YouTube:
        def videos(self):
            return Videos()

    result = upload_approved_video(
        YouTube(), video, title="Kadhoviyam episode",
        description="Original Tamil story.", made_for_kids=False,
        contains_synthetic_media=True,
    )
    assert captured["body"]["status"]["privacyStatus"] == "private"
    assert captured["body"]["status"]["containsSyntheticMedia"] is True
    assert captured["body"]["status"]["selfDeclaredMadeForKids"] is False
    assert result["video_id"] == "video123"


def test_upload_rejects_non_boolean_synthetic_disclosure(tmp_path):
    import pytest

    video = tmp_path / "episode.mp4"
    video.write_bytes(b"fake mp4")
    with pytest.raises(ValueError, match="contains_synthetic_media"):
        upload_approved_video(
            object(), video, title="Title", description="Description",
            made_for_kids=False, contains_synthetic_media="yes",
        )
