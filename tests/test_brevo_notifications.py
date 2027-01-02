from email.message import EmailMessage

from modules.production_manager import brevo_notifications


class FakeSMTP:
    def __init__(self, host, port, timeout):
        self.host, self.port, self.timeout = host, port, timeout
        self.calls = []
        self.sent = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def ehlo(self):
        self.calls.append("ehlo")

    def starttls(self, context):
        self.calls.append(("starttls", context))

    def login(self, username, password):
        self.calls.append(("login", username, password))

    def send_message(self, message):
        self.sent = message
        return {}


def test_send_email_brevo_uses_smtp_relay(monkeypatch):
    captured = {}
    monkeypatch.setenv("BREVO_SMTP_LOGIN", "account@smtp-brevo.com")
    monkeypatch.setenv("BREVO_SMTP_KEY", "smtp-secret")
    monkeypatch.setenv("BREVO_SENDER_EMAIL", "kadhoviyam@gmail.com")

    def fake_smtp(host, port, timeout):
        instance = FakeSMTP(host, port, timeout)
        captured["smtp"] = instance
        return instance

    monkeypatch.setattr(brevo_notifications.smtplib, "SMTP", fake_smtp)
    result = brevo_notifications.send_email_brevo(
        recipient="kadhoviyam@gmail.com",
        subject="Kadhoviyam test",
        body="A test notification.",
    )

    smtp = captured["smtp"]
    assert smtp.host == "smtp-relay.brevo.com"
    assert smtp.port == 587
    assert smtp.timeout == 30
    assert ("login", "account@smtp-brevo.com", "smtp-secret") in smtp.calls
    assert isinstance(smtp.sent, EmailMessage)
    assert smtp.sent["To"] == "kadhoviyam@gmail.com"
    assert smtp.sent["Subject"] == "Kadhoviyam test"
    assert smtp.sent.get_content().strip() == "A test notification."
    assert result["message_id"] == smtp.sent["Message-ID"]


def test_send_email_brevo_requires_smtp_credentials(monkeypatch):
    monkeypatch.delenv("BREVO_SMTP_LOGIN", raising=False)
    monkeypatch.delenv("BREVO_SMTP_KEY", raising=False)
    try:
        brevo_notifications.send_email_brevo(
            recipient="kadhoviyam@gmail.com", subject="Test", body="Body"
        )
    except RuntimeError as exc:
        assert "BREVO_SMTP_LOGIN" in str(exc)
    else:
        raise AssertionError("Missing Brevo SMTP credentials must be rejected.")


def test_send_email_brevo_does_not_leak_credentials_on_auth_failure(monkeypatch):
    import smtplib

    monkeypatch.setenv("BREVO_SMTP_LOGIN", "smtp-login")
    monkeypatch.setenv("BREVO_SMTP_KEY", "very-secret-smtp-key")
    monkeypatch.setenv("BREVO_SENDER_EMAIL", "kadhoviyam@gmail.com")

    class BadSMTP(FakeSMTP):
        def login(self, username, password):
            raise smtplib.SMTPAuthenticationError(535, b"authentication failed")

    monkeypatch.setattr(brevo_notifications.smtplib, "SMTP", BadSMTP)
    try:
        brevo_notifications.send_email_brevo(
            recipient="kadhoviyam@gmail.com", subject="Test", body="Body"
        )
    except RuntimeError as exc:
        assert "very-secret-smtp-key" not in str(exc)
        assert "authentication failed" in str(exc)
    else:
        raise AssertionError("SMTP authentication failure must be reported.")
