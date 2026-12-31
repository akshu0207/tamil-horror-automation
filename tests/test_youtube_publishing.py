from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType, SimpleNamespace
import sys
import pytest

from modules.production_manager.store import ProductionStore
from modules.production_manager.youtube_api import upload_approved_video


def test_upload_requires_nonempty_mp4(tmp_path):
    path=tmp_path/"video.mp4"
    path.write_bytes(b"")
    with pytest.raises(ValueError,match="non-empty MP4"):
        upload_approved_video(object(),path,title="Title",description="Description",made_for_kids=False)


def test_upload_rejects_non_mp4(tmp_path):
    path=tmp_path/"video.mov"
    path.write_bytes(b"video")
    with pytest.raises(ValueError,match="MP4"):
        upload_approved_video(object(),path,title="Title",description="Description",made_for_kids=False)


def test_upload_rejects_naive_or_past_schedule(tmp_path):
    path=tmp_path/"video.mp4"
    path.write_bytes(b"video")
    with pytest.raises(ValueError,match="future timezone-aware"):
        upload_approved_video(object(),path,title="Title",description="Description",made_for_kids=False,
                              publish_at="2020-01-01T10:00:00")


def test_store_reports_missing_pending_and_approved_upload_approval(tmp_path):
    store=ProductionStore(tmp_path/"production.db")
    assert store.approval_status("youtube_upload","clip-1") is None
    store.request_approval("youtube_upload","clip-1")
    assert store.approval_status("youtube_upload","clip-1")=="pending"
    store.decide_approval("youtube_upload","clip-1",approved=True,note="Reviewed final render")
    assert store.approval_status("youtube_upload","clip-1")=="approved"


def test_upload_builds_private_scheduled_request(tmp_path,monkeypatch):
    path=tmp_path/"video.mp4"
    path.write_bytes(b"video")
    class Media:
        def __init__(self,*args,**kwargs): pass
    package=ModuleType("googleapiclient")
    package.__path__=[]
    http_module=ModuleType("googleapiclient.http")
    http_module.MediaFileUpload=Media
    package.http=http_module
    monkeypatch.setitem(sys.modules,"googleapiclient",package)
    monkeypatch.setitem(sys.modules,"googleapiclient.http",http_module)
    class Request:
        def __init__(self,body): self.body=body; self.calls=0
        def next_chunk(self):
            self.calls+=1
            return None,({"id":"abc123","status":{"uploadStatus":"uploaded"}} if self.calls==1 else None)
    class Videos:
        def insert(self,**kwargs):
            self.kwargs=kwargs
            return Request(kwargs["body"])
    class Api:
        def __init__(self): self.resource=Videos()
        def videos(self): return self.resource
    api=Api()
    scheduled=(datetime.now(timezone.utc)+timedelta(days=2)).isoformat()
    result=upload_approved_video(api,path,title="Title",description="Synopsis",
                                 made_for_kids=False,tags=["Tamil horror"],publish_at=scheduled)
    assert result["video_id"]=="abc123"
    assert api.resource.kwargs["body"]["status"]["privacyStatus"]=="private"
    assert api.resource.kwargs["body"]["status"]["publishAt"].endswith("Z")
