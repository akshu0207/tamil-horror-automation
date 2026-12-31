from types import SimpleNamespace

from modules.production_manager.youtube_api import (
    get_video_analytics,
    list_channel_videos,
    list_video_comments,
)


class FakeResource:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def list(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(execute=lambda: self.response)


class FakeYouTube:
    def __init__(self, threads=None, replies=None, playlist=None):
        self.thread_resource = FakeResource(threads or {"items": []})
        self.reply_resource = FakeResource(replies or {"items": []})
        self.playlist_resource = FakeResource(playlist or {"items": []})

    def commentThreads(self):
        return self.thread_resource

    def comments(self):
        return self.reply_resource

    def playlistItems(self):
        return self.playlist_resource


def test_list_channel_videos_maps_upload_playlist_items():
    api = FakeYouTube(playlist={"items": [{
        "snippet": {"title": "Episode 1", "publishedAt": "2026-12-01T00:00:00Z",
                    "description": "Tamil horror"},
        "contentDetails": {"videoId": "abc123"},
    }]})
    videos = list_channel_videos(api, "uploads")
    assert len(videos) == 1
    assert videos[0].video_id == "abc123"
    assert videos[0].title == "Episode 1"


def test_list_video_comments_fetches_missing_replies():
    api = FakeYouTube(
        threads={"items": [{
            "snippet": {
                "topLevelComment": {"id": "top1", "snippet": {
                    "authorDisplayName": "Viewer", "textOriginal": "Super story",
                    "publishedAt": "2026-12-01T00:00:00Z",
                }},
                "totalReplyCount": 2,
            },
            "replies": {"comments": [{
                "id": "reply1", "snippet": {
                    "authorDisplayName": "Creator", "textOriginal": "Thank you!",
                    "publishedAt": "2026-12-01T01:00:00Z",
                }
            }]},
        }]},
        replies={"items": [
            {"id": "reply1", "snippet": {"textOriginal": "Thank you!"}},
            {"id": "reply2", "snippet": {
                "authorDisplayName": "Viewer", "textOriginal": "Waiting for part 2",
                "publishedAt": "2026-12-01T02:00:00Z",
            }},
        ]},
    )
    comments = list_video_comments(api, "abc123")
    assert [comment.comment_id for comment in comments] == ["top1", "reply1", "reply2"]
    assert comments[-1].parent_id == "top1"
    assert api.reply_resource.calls[0]["parentId"] == "top1"


def test_get_video_analytics_returns_source_and_date_window():
    class Reports:
        def query(self, **kwargs):
            self.kwargs = kwargs
            return SimpleNamespace(execute=lambda: {
                "columnHeaders": [{"name": "views"}], "rows": [[123]]
            })

    class Analytics:
        def __init__(self):
            self.resource = Reports()

        def reports(self):
            return self.resource

    api = Analytics()
    result = get_video_analytics(api, "abc123", "2026-12-01", "2026-12-30")
    assert result["rows"] == [[123]]
    assert result["source"] == "YouTube Analytics API"
    assert api.resource.kwargs["filters"] == "video==abc123"
    assert "averageViewPercentage" in api.resource.kwargs["metrics"]


def test_public_video_statistics_returns_fresh_public_counters():
    class Videos:
        def list(self, **kwargs):
            self.kwargs = kwargs
            return SimpleNamespace(execute=lambda: {"items": [{
                "id": "abc123",
                "snippet": {"title": "Episode 1", "publishedAt": "2026-12-01T00:00:00Z"},
                "statistics": {"viewCount": "321", "likeCount": "20", "commentCount": "4"},
                "contentDetails": {"duration": "PT45S"},
                "status": {"privacyStatus": "public"},
            }]})

    class Api:
        def __init__(self):
            self.resource = Videos()

        def videos(self):
            return self.resource

    api = Api()
    rows = __import__(
        "modules.production_manager.youtube_api", fromlist=["get_public_video_statistics"]
    ).get_public_video_statistics(api, ["abc123"])
    assert rows[0]["view_count"] == 321
    assert rows[0]["like_count"] == 20
    assert rows[0]["source"] == "YouTube Data API public statistics"
    assert api.resource.kwargs["id"] == "abc123"


def test_public_video_statistics_handles_empty_ids():
    from modules.production_manager.youtube_api import get_public_video_statistics

    assert get_public_video_statistics(object(), []) == []


def test_list_channel_videos_respects_requested_limit():
    api = FakeYouTube(playlist={"items": [
        {"snippet": {"title": "One"}, "contentDetails": {"videoId": "one"}},
        {"snippet": {"title": "Two"}, "contentDetails": {"videoId": "two"}},
    ]})
    videos = list_channel_videos(api, "uploads", limit=1)
    assert [video.video_id for video in videos] == ["one"]
    assert api.playlist_resource.calls[0]["maxResults"] == 1
