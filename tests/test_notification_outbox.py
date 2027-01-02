from modules.production_manager.notification_outbox import (
    NotificationOutbox,
    notify_event,
    notify_low_flow_credits,
)


def test_outbox_deduplicates_important_events(tmp_path):
    outbox = NotificationOutbox(tmp_path / "production.db")
    first = outbox.enqueue(
        "review_ready", subject="Ready", body="Review the completed videos.",
        dedupe_key="review-ready:ep001",
    )
    second = outbox.enqueue(
        "review_ready", subject="Ready again", body="Duplicate event.",
        dedupe_key="review-ready:ep001",
    )
    assert first == second
    assert outbox.pending_count() == 1
    assert outbox.list_notifications()[0]["event"] == "review_ready"


def test_unknown_event_is_rejected(tmp_path):
    outbox = NotificationOutbox(tmp_path / "production.db")
    try:
        outbox.enqueue("routine_progress", subject="Progress", body="Step complete", dedupe_key="progress:1")
    except ValueError as exc:
        assert "Unsupported notification event" in str(exc)
    else:
        raise AssertionError("Routine progress must not enter the notification outbox.")


def test_missing_gmail_setup_keeps_event_pending(tmp_path, monkeypatch):
    monkeypatch.delenv("KADHOVIYAM_NOTIFICATION_EMAIL", raising=False)
    result = notify_event(
        "production_attention", details="The finalizer was blocked.",
        dedupe_key="production-attention:ep002", database=tmp_path / "production.db",
    )
    assert result["sent"] == 0
    assert result["pending"] == 1
    assert "KADHOVIYAM_NOTIFICATION_EMAIL" in result["setup_required"]


def test_flush_sends_pending_alert_and_records_message_id(tmp_path, monkeypatch):
    from modules.production_manager import gmail_notifications

    monkeypatch.setenv("KADHOVIYAM_NOTIFICATION_EMAIL", "kadhoviyam@gmail.com")
    outbox = NotificationOutbox(tmp_path / "production.db")
    notification_id = outbox.enqueue(
        "upload_success", subject="Upload succeeded", body="Uploaded privately.",
        dedupe_key="upload-success:review-1",
    )
    monkeypatch.setattr(gmail_notifications, "build_gmail_service", lambda *args: object())
    monkeypatch.setattr(
        gmail_notifications, "send_email",
        lambda service, **kwargs: {"message_id": "gmail-message-1", "thread_id": "thread-1"},
    )
    result = outbox.flush()
    assert result["sent"] == 1
    assert result["pending"] == 0
    saved = outbox.list_notifications()[0]
    assert saved["id"] == notification_id
    assert saved["status"] == "sent"
    assert saved["message_id"] == "gmail-message-1"



def test_low_flow_credit_alert_only_triggers_for_known_low_balance(tmp_path, monkeypatch):
    monkeypatch.delenv("KADHOVIYAM_NOTIFICATION_EMAIL", raising=False)
    database = tmp_path / "production.db"
    assert notify_low_flow_credits(
        {"status": "unavailable", "profile": "flow-test", "available_credits": None},
        threshold=12, database=database,
    ) is None
    assert notify_low_flow_credits(
        {"status": "available", "profile": "flow-test", "available_credits": 13},
        threshold=12, database=database,
    ) is None
    result = notify_low_flow_credits(
        {"status": "available", "profile": "flow-test", "available_credits": 12},
        threshold=12, database=database,
    )
    assert result["pending"] == 1
    outbox = NotificationOutbox(database)
    assert outbox.list_notifications()[0]["event"] == "flow_credit_warning"



def test_outbox_prefers_smtp_when_app_password_is_configured(tmp_path, monkeypatch):
    from modules.production_manager import gmail_notifications

    monkeypatch.setenv("KADHOVIYAM_NOTIFICATION_EMAIL", "kadhoviyam@gmail.com")
    monkeypatch.setenv("KADHOVIYAM_GMAIL_APP_PASSWORD", "local-app-password")
    outbox = NotificationOutbox(tmp_path / "production.db")
    outbox.enqueue(
        "review_ready", subject="Ready for review", body="Six videos are ready.",
        dedupe_key="review-ready:episode-smtp",
    )
    captured = {}
    monkeypatch.setattr(
        gmail_notifications, "send_email_smtp",
        lambda **kwargs: captured.update(kwargs) or {"message_id": "smtp-message", "thread_id": ""},
    )
    result = outbox.flush()
    assert result["sent"] == 1
    assert captured["recipient"] == "kadhoviyam@gmail.com"
    assert captured["subject"] == "Ready for review"
    assert outbox.list_notifications()[0]["message_id"] == "smtp-message"



def test_outbox_prefers_brevo_smtp_when_credentials_are_configured(tmp_path, monkeypatch):
    from modules.production_manager import brevo_notifications

    monkeypatch.setenv("KADHOVIYAM_NOTIFICATION_EMAIL", "kadhoviyam@gmail.com")
    monkeypatch.setenv("BREVO_SMTP_LOGIN", "smtp-login")
    monkeypatch.setenv("BREVO_SMTP_KEY", "local-test-key")
    monkeypatch.setenv("KADHOVIYAM_GMAIL_APP_PASSWORD", "do-not-use-gmail-smtp")
    outbox = NotificationOutbox(tmp_path / "production.db")
    outbox.enqueue(
        "review_ready", subject="Ready for review", body="A finished video is ready.",
        dedupe_key="review-ready:brevo",
    )
    captured = {}
    monkeypatch.setattr(
        brevo_notifications, "send_email_brevo",
        lambda **kwargs: captured.update(kwargs) or {"message_id": "brevo-message", "thread_id": ""},
    )
    result = outbox.flush()
    assert result["sent"] == 1
    assert captured["recipient"] == "kadhoviyam@gmail.com"
    assert captured["subject"] == "Ready for review"
    assert outbox.list_notifications()[0]["message_id"] == "brevo-message"
