"""Brevo SMTP relay sender for Kadhoviyam production notifications.

Credentials are read only from the local environment/.env and are never logged.
"""
from __future__ import annotations

import argparse
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid


def send_email_brevo(
    *, recipient: str, subject: str, body: str,
    sender: str | None = None, sender_name: str | None = None,
    smtp_login: str | None = None, smtp_key: str | None = None,
) -> dict[str, str]:
    """Send one transactional text email through Brevo's SMTP relay."""
    from dotenv import load_dotenv
    load_dotenv()

    username = (smtp_login or os.getenv("BREVO_SMTP_LOGIN", "")).strip()
    password = (smtp_key or os.getenv("BREVO_SMTP_KEY", "")).strip()
    source = (sender or os.getenv("BREVO_SENDER_EMAIL") or
              os.getenv("KADHOVIYAM_GMAIL_ADDRESS") or "").strip()
    name = (sender_name or os.getenv("BREVO_SENDER_NAME") or "Kadhoviyam").strip()
    if not username or not password:
        raise RuntimeError(
            "Set BREVO_SMTP_LOGIN and BREVO_SMTP_KEY in your local .env file. "
            "Use the SMTP Login shown in Brevo and its SMTP key."
        )
    if not source or "@" not in source or not recipient or "@" not in recipient:
        raise ValueError("Valid verified Brevo sender and notification recipient addresses are required.")
    if not subject.strip() or not body.strip():
        raise ValueError("Email subject and body are required.")

    message = EmailMessage()
    message["From"] = formataddr((name, source))
    message["To"] = recipient.strip()
    message["Subject"] = subject.strip()
    message["Message-ID"] = make_msgid()
    message.set_content(body)

    host = os.getenv("BREVO_SMTP_HOST", "smtp-relay.brevo.com").strip()
    try:
        port = int(os.getenv("BREVO_SMTP_PORT", "587"))
    except ValueError:
        raise ValueError("BREVO_SMTP_PORT must be a valid port number.") from None

    try:
        with smtplib.SMTP(host, port, timeout=30) as server:
            server.ehlo()
            server.starttls(context=ssl.create_default_context())
            server.ehlo()
            server.login(username, password)
            refused = server.send_message(message)
            if refused:
                raise RuntimeError("Brevo SMTP refused one or more recipient addresses.")
    except smtplib.SMTPAuthenticationError:
        raise RuntimeError(
            "Brevo SMTP authentication failed. Check BREVO_SMTP_LOGIN and BREVO_SMTP_KEY "
            "against the SMTP Login and SMTP key shown in Brevo."
        ) from None
    except (smtplib.SMTPException, OSError) as exc:
        # Never include credential values in diagnostics.
        raise RuntimeError(f"Brevo SMTP delivery failed: {type(exc).__name__}") from None

    return {"message_id": str(message["Message-ID"]), "thread_id": ""}


def main() -> int:
    from dotenv import load_dotenv
    load_dotenv()
    parser = argparse.ArgumentParser(description="Send one Kadhoviyam Brevo SMTP test email.")
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--recipient", default=os.getenv("KADHOVIYAM_NOTIFICATION_EMAIL", ""))
    args = parser.parse_args()
    if not args.test:
        parser.error("Use --test to send one real test email.")
    result = send_email_brevo(
        recipient=args.recipient,
        subject="Kadhoviyam · Brevo SMTP connection test",
        body="Brevo SMTP is connected to your local Kadhoviyam production project.\n\nThis is a test notification.",
    )
    print(f"Brevo SMTP accepted the test email. Message ID: {result['message_id']}")
    print("Check the recipient inbox and spam folder to confirm delivery.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
