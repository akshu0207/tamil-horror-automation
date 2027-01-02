import json

from modules.production_manager import brevo_notifications


class _Response:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return b'{"messageId":"brevo-message-123"}'


def test_send_email_brevo_posts_transactional_email(monkeypatch):
    captured = {}
    monkeypatch.setenv("BREVO_API_KEY", "secret-test-key")
    monkeypatch.setenv("BREVO_SENDER_EMAIL", "kadhoviyam@gmail.com")

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["headers"] = dict(request.header_items())
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        captured["timeout"] = timeout
        return _Response()

    monkeypatch.setattr(brevo_notifications, "urlopen", fake_urlopen)
    result = brevo_notifications.send_email_brevo(
        recipient="kadhoviyam@gmail.com",
        subject="Kadhoviyam test",
        body="A test notification.",
    )

    assert captured["url"] == "https://api.brevo.com/v3/smtp/email"
    assert captured["payload"]["sender"] == {
        "name": "Kadhoviyam", "email": "kadhoviyam@gmail.com"
    }
    assert captured["payload"]["to"] == [{"email": "kadhoviyam@gmail.com"}]
    assert captured["payload"]["textContent"] == "A test notification."
    assert captured["timeout"] == 30
    assert result["message_id"] == "brevo-message-123"


def test_send_email_brevo_requires_api_key(monkeypatch):
    monkeypatch.delenv("BREVO_API_KEY", raising=False)
    try:
        brevo_notifications.send_email_brevo(
            recipient="kadhoviyam@gmail.com", subject="Test", body="Body"
        )
    except RuntimeError as exc:
        assert "BREVO_API_KEY" in str(exc)
    else:
        raise AssertionError("Missing Brevo key must be rejected.")
