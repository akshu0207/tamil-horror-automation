"""Read-only YouTube Data and Analytics API adapter.

OAuth credentials and tokens are local-only. This adapter intentionally exposes
no upload, delete, moderation, or comment-reply methods.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


YOUTUBE_READONLY_SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
ANALYTICS_READONLY_SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"
DEFAULT_SCOPES = (YOUTUBE_READONLY_SCOPE, ANALYTICS_READONLY_SCOPE)


@dataclass(frozen=True)
class YouTubeVideo:
    video_id: str
    title: str
    published_at: str
    description: str = ""
    privacy_status: str = "public"


@dataclass(frozen=True)
class YouTubeComment:
    comment_id: str
    video_id: str
    author: str
    text: str
    published_at: str
    like_count: int = 0
    parent_id: str | None = None


def build_readonly_services(
    client_secrets_file: str | Path,
    token_file: str | Path,
    *,
    scopes: tuple[str, ...] = DEFAULT_SCOPES,
) -> tuple[Any, Any]:
    """Run desktop OAuth once, cache token locally, and build read-only APIs."""
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError(
            "Install the optional YouTube dependencies from requirements-youtube.txt."
        ) from exc

    secrets_path = Path(client_secrets_file)
    token_path = Path(token_file)
    if not secrets_path.is_file():
        raise FileNotFoundError(f"Google OAuth client file not found: {secrets_path}")

    credentials = None
    if token_path.is_file():
        credentials = Credentials.from_authorized_user_file(str(token_path), list(scopes))
    if credentials and credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
    if not credentials or not credentials.valid:
        flow = InstalledAppFlow.from_client_secrets_file(str(secrets_path), list(scopes))
        credentials = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(credentials.to_json(), encoding="utf-8")
    try:
        token_path.chmod(0o600)
    except OSError:
        pass

    youtube = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    analytics = build("youtubeAnalytics", "v2", credentials=credentials, cache_discovery=False)
    return youtube, analytics


def build_public_comments_service(api_key: str) -> Any:
    """Build a key-authenticated service for public published comments only."""
    if not api_key.strip():
        raise ValueError("A YouTube Data API key is required for public comment reads.")
    try:
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError(
            "Install the optional YouTube dependencies from requirements-youtube.txt."
        ) from exc
    return build("youtube", "v3", developerKey=api_key, cache_discovery=False)


def get_authenticated_channel(youtube: Any) -> dict[str, str]:
    response = youtube.channels().list(
        part="id,snippet,contentDetails", mine=True, maxResults=1
    ).execute()
    items = response.get("items", [])
    if not items:
        raise RuntimeError("No YouTube channel was returned for the authenticated Google account.")
    channel = items[0]
    return {
        "channel_id": channel["id"],
        "title": channel.get("snippet", {}).get("title", ""),
        "uploads_playlist_id": channel.get("contentDetails", {}).get(
            "relatedPlaylists", {}
        ).get("uploads", ""),
    }


def list_channel_videos(
    youtube: Any, uploads_playlist_id: str, *, limit: int | None = None
) -> list[YouTubeVideo]:
    if limit is not None and limit < 1:
        raise ValueError("limit must be positive when supplied.")
    videos: list[YouTubeVideo] = []
    page_token = None
    while True:
        response = youtube.playlistItems().list(
            part="snippet,contentDetails", playlistId=uploads_playlist_id,
            maxResults=min(50, limit - len(videos)) if limit is not None else 50, pageToken=page_token,
        ).execute()
        for item in response.get("items", []):
            snippet = item.get("snippet", {})
            details = item.get("contentDetails", {})
            video_id = details.get("videoId") or snippet.get("resourceId", {}).get("videoId")
            if video_id:
                videos.append(YouTubeVideo(
                    video_id=video_id,
                    title=snippet.get("title", ""),
                    published_at=details.get("videoPublishedAt", snippet.get("publishedAt", "")),
                    description=snippet.get("description", ""),
                ))
            if limit is not None and len(videos) >= limit:
                break
        if limit is not None and len(videos) >= limit:
            break
        page_token = response.get("nextPageToken")
        if not page_token:
            break
    return videos


def list_video_comments(youtube: Any, video_id: str) -> list[YouTubeComment]:
    """Retrieve every public top-level comment and all available direct replies."""
    comments: list[YouTubeComment] = []
    page_token = None
    while True:
        response = youtube.commentThreads().list(
            part="snippet,replies", videoId=video_id, textFormat="plainText",
            maxResults=100, pageToken=page_token, order="time",
        ).execute()
        for thread in response.get("items", []):
            snippet = thread.get("snippet", {})
            top = snippet.get("topLevelComment", {})
            top_snippet = top.get("snippet", {})
            top_id = top.get("id", "")
            comments.append(YouTubeComment(
                comment_id=top_id, video_id=video_id,
                author=top_snippet.get("authorDisplayName", ""),
                text=top_snippet.get("textOriginal", top_snippet.get("textDisplay", "")),
                published_at=top_snippet.get("publishedAt", ""),
                like_count=top_snippet.get("likeCount", 0),
            ))
            embedded = thread.get("replies", {}).get("comments", [])
            for reply in embedded:
                rs = reply.get("snippet", {})
                comments.append(YouTubeComment(
                    comment_id=reply.get("id", ""), video_id=video_id,
                    author=rs.get("authorDisplayName", ""),
                    text=rs.get("textOriginal", rs.get("textDisplay", "")),
                    published_at=rs.get("publishedAt", ""),
                    like_count=rs.get("likeCount", 0), parent_id=top_id,
                ))
            if snippet.get("totalReplyCount", 0) > len(embedded) and top_id:
                reply_token = None
                while True:
                    replies = youtube.comments().list(
                        part="snippet", parentId=top_id, textFormat="plainText",
                        maxResults=100, pageToken=reply_token,
                    ).execute()
                    for reply in replies.get("items", []):
                        rs = reply.get("snippet", {})
                        # Avoid duplicate replies already embedded in the thread.
                        if any(c.comment_id == reply.get("id") for c in comments):
                            continue
                        comments.append(YouTubeComment(
                            comment_id=reply.get("id", ""), video_id=video_id,
                            author=rs.get("authorDisplayName", ""),
                            text=rs.get("textOriginal", rs.get("textDisplay", "")),
                            published_at=rs.get("publishedAt", ""),
                            like_count=rs.get("likeCount", 0), parent_id=top_id,
                        ))
                    reply_token = replies.get("nextPageToken")
                    if not reply_token:
                        break
        page_token = response.get("nextPageToken")
        if not page_token:
            break
    return comments


def get_public_video_statistics(youtube: Any, video_ids: list[str]) -> list[dict[str, Any]]:
    """Fetch current public counters in batches of at most 50 video IDs."""
    if not video_ids:
        return []
    records: list[dict[str, Any]] = []
    for start in range(0, len(video_ids), 50):
        batch = video_ids[start:start + 50]
        response = youtube.videos().list(
            part="snippet,statistics,contentDetails,status",
            id=",".join(batch), maxResults=50,
        ).execute()
        for item in response.get("items", []):
            records.append({
                "video_id": item.get("id", ""),
                "title": item.get("snippet", {}).get("title", ""),
                "published_at": item.get("snippet", {}).get("publishedAt", ""),
                "view_count": int(item.get("statistics", {}).get("viewCount", 0)),
                "like_count": int(item.get("statistics", {}).get("likeCount", 0)),
                "comment_count": int(item.get("statistics", {}).get("commentCount", 0)),
                "duration": item.get("contentDetails", {}).get("duration", ""),
                "privacy_status": item.get("status", {}).get("privacyStatus", ""),
                "source": "YouTube Data API public statistics",
            })
    return records


def get_video_analytics(
    analytics: Any,
    video_id: str,
    start_date: str,
    end_date: str,
) -> dict[str, Any]:
    """Return supported channel-owner metrics for one video and date window."""
    response = analytics.reports().query(
        ids="channel==MINE",
        startDate=start_date,
        endDate=end_date,
        dimensions="video",
        filters=f"video=={video_id}",
        metrics=(
            "views,engagedViews,estimatedMinutesWatched,averageViewDuration,"
            "averageViewPercentage,likes,comments,shares,subscribersGained,subscribersLost"
        ),
    ).execute()
    return {
        "column_headers": response.get("columnHeaders", []),
        "rows": response.get("rows", []),
        "start_date": start_date,
        "end_date": end_date,
        "video_id": video_id,
        "retrieved_at": response.get("kind", "youtubeAnalytics#resultTable"),
        "source": "YouTube Analytics API",
    }



YOUTUBE_UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"


def build_upload_service(
    client_secrets_file: str | Path,
    token_file: str | Path,
) -> Any:
    """Create a separate OAuth token restricted to the YouTube upload scope."""
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError(
            "Install the optional YouTube dependencies from requirements-youtube.txt."
        ) from exc

    secrets_path, token_path = Path(client_secrets_file), Path(token_file)
    if not secrets_path.is_file():
        raise FileNotFoundError(f"Google OAuth client file not found: {secrets_path}")
    scopes = [YOUTUBE_UPLOAD_SCOPE]
    credentials = None
    if token_path.is_file():
        try:
            credentials = Credentials.from_authorized_user_file(str(token_path), scopes)
        except (ValueError, KeyError):
            credentials = None
        if credentials and not credentials.has_scopes(scopes):
            credentials = None
    if credentials and credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
    if not credentials or not credentials.valid:
        flow = InstalledAppFlow.from_client_secrets_file(str(secrets_path), scopes)
        credentials = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(credentials.to_json(), encoding="utf-8")
    try:
        token_path.chmod(0o600)
    except OSError:
        pass
    return build("youtube", "v3", credentials=credentials, cache_discovery=False)


def upload_approved_video(
    youtube: Any,
    video_path: str | Path,
    *,
    title: str,
    description: str,
    made_for_kids: bool,
    contains_synthetic_media: bool = False,
    tags: list[str] | tuple[str, ...] = (),
    category_id: str = "24",
    publish_at: str | None = None,
    privacy_status: str = "private",
) -> dict[str, Any]:
    """Upload one reviewed MP4. Scheduled uploads remain private until publishAt."""
    path = Path(video_path)
    if not path.is_file():
        raise FileNotFoundError(f"Video file not found: {path}")
    if path.suffix.lower() != ".mp4" or path.stat().st_size == 0:
        raise ValueError("Upload requires a non-empty MP4 file.")
    if not title.strip() or not description.strip():
        raise ValueError("Reviewed title and description are required.")
    if privacy_status not in {"private", "unlisted", "public"}:
        raise ValueError("privacy_status must be private, unlisted or public.")
    if not isinstance(made_for_kids, bool):
        raise ValueError("made_for_kids must be explicitly reviewed as true or false.")
    if not isinstance(contains_synthetic_media, bool):
        raise ValueError("contains_synthetic_media must be explicitly reviewed as true or false.")
    if not isinstance(tags, (list, tuple)) or any(not isinstance(tag, str) for tag in tags):
        raise ValueError("tags must be a list of text values.")
    if len(title.strip()) > 100 or len(description) > 5000:
        raise ValueError("YouTube title must be at most 100 characters and description at most 5000.")
    body: dict[str, Any] = {
        "snippet": {"title": title.strip(), "description": description.strip(),
                    "tags": list(tags), "categoryId": str(category_id)},
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": made_for_kids,
            "containsSyntheticMedia": contains_synthetic_media,
        },
    }
    if publish_at:
        from datetime import datetime, timezone
        scheduled = datetime.fromisoformat(publish_at.replace("Z", "+00:00"))
        if scheduled.tzinfo is None or scheduled <= datetime.now(timezone.utc):
            raise ValueError("publish_at must be a future timezone-aware timestamp.")
        body["status"] = {
            "privacyStatus": "private",
            "publishAt": scheduled.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            "selfDeclaredMadeForKids": made_for_kids,
            "containsSyntheticMedia": contains_synthetic_media,
        }
    try:
        from googleapiclient.http import MediaFileUpload
    except ImportError as exc:
        raise RuntimeError(
            "Install the optional YouTube dependencies from requirements-youtube.txt."
        ) from exc
    request = youtube.videos().insert(
        part="snippet,status", body=body,
        media_body=MediaFileUpload(str(path), mimetype="video/mp4", resumable=True),
    )
    response = None
    while response is None:
        _, response = request.next_chunk()
    return {
        "video_id": response.get("id", ""),
        "watch_url": f"https://www.youtube.com/watch?v={response.get('id', '')}",
        "privacy_status": body["status"]["privacyStatus"],
        "publish_at": body["status"].get("publishAt"),
        "upload_status": response.get("status", {}).get("uploadStatus", "uploaded"),
    }


def comments_to_dict(comments: list[YouTubeComment]) -> list[dict[str, Any]]:
    return [asdict(comment) for comment in comments]
