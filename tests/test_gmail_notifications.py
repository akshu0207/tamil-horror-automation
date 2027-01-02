from email import policy
from email.parser import BytesParser
import base64

from modules.production_manager.gmail_notifications import send_email, send_email_smtp, send_review_preview_notification


class _FakeMessages:
    def __init__(self):
        self.body = None

    def send(self, *, userId, body):
        self.body = body
        return self

    def execute(self):
        return {"id": "message-123", "threadId": "thread-123"}


class _FakeUsers:
    def __init__(self):
        self.messages_api = _FakeMessages()

    def messages(self):
        return self.messages_api


class _FakeService:
    def __init__(self):
        self.users_api = _FakeUsers()

    def users(self):
        return self.users_api


def test_send_email_attaches_video_preview(tmp_path):
    video = tmp_path / "preview.mp4"
    video.write_bytes(b"fake-mp4-preview")
    service = _FakeService()

    result = send_email(
        service, recipient="kadhoviyam@gmail.com", subject="Ready for review",
        body="Please review.", attachment_path=str(video),
    )

    raw = base64.urlsafe_b64decode(service.users_api.messages_api.body["raw"])
    message = BytesParser(policy=policy.default).parsebytes(raw)
    attachments = list(message.iter_attachments())
    assert result["message_id"] == "message-123"
    assert message["To"] == "kadhoviyam@gmail.com"
    assert len(attachments) == 1
    assert attachments[0].get_filename() == "preview.mp4"
    assert attachments[0].get_payload(decode=True) == b"fake-mp4-preview"


def test_review_preview_notification_uses_configured_recipient_and_attachment(tmp_path, monkeypatch):
    video = tmp_path / "episode.mp4"
    video.write_bytes(b"video")
    monkeypatch.setenv("KADHOVIYAM_NOTIFICATION_EMAIL", "kadhoviyam@gmail.com")
    service = _FakeService()

    send_review_preview_notification(
        review_id=7, title="Episode 1", video_path=str(video), service=service,
    )

    raw = base64.urlsafe_b64decode(service.users_api.messages_api.body["raw"])
    message = BytesParser(policy=policy.default).parsebytes(raw)
    assert message["To"] == "kadhoviyam@gmail.com"
    assert "Video ready for review" in message["Subject"]
    assert list(message.iter_attachments())[0].get_filename() == "episode.mp4"



def test_send_email_smtp_uses_local_app_password_without_oauth(tmp_path, monkeypatch):
    import smtplib

    monkeypatch.setenv("KADHOVIYAM_GMAIL_ADDRESS", "kadhoviyam@gmail.com")
    monkeypatch.setenv("KADHOVIYAM_GMAIL_APP_PASSWORD", "abcd efgh ijkl mnop")
    captured = {}

    class FakeSMTP:
        def __init__(self, host, port, context, timeout):
            captured["connection"] = (host, port, timeout)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def login(self, user, password):
            captured["login"] = (user, password)

        def send_message(self, message):
            captured["message"] = message

    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    result = send_email_smtp(
        recipient="kadhoviyam@gmail.com", subject="Kadhoviyam alert",
        body="A finished video is ready.",
    )
    assert captured["connection"] == ("smtp.gmail.com", 465, 30)
    assert captured["login"] == ("kadhoviyam@gmail.com", "abcdefghijklmnop")
    assert captured["message"]["To"] == "kadhoviyam@gmail.com"
    assert result["message_id"]
