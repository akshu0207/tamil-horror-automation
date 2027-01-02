"""Brevo transactional email sender for Kadhoviyam notifications.

Credentials are read only from the local environment/.env and are never logged.
"""
from __future__ import annotations

import argparse
import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

API_URL = "https://api.brevo.com/v3/smtp/email"


def send_email_brevo(
    *, recipient: str, subject: str, body: str,
    sender: str | None = None, sender_name: str | None = None,
    api_key: str | None = None,
) -> dict[str, str]:
    """Send one transactional text email through Brevo's v3 API."""
    from dotenv import load_dotenv
    load_dotenv()
    key = (api_key or os.getenv("BREVO_API_KEY", "")).strip()
    source = (sender or os.getenv("BREVO_SENDER_EMAIL") or
              os.getenv("KADHOVIYAM_GMAIL_ADDRESS") or "").strip()
    name = (sender_name or os.getenv("BREVO_SENDER_NAME") or "Kadhoviyam").strip()
    if not key:
        raise RuntimeError("Set BREVO_API_KEY in your local .env file.")
    if not source or "@" not in source or not recipient or "@" not in recipient:
        raise ValueError("Valid verified Brevo sender and notification recipient addresses are required.")
    if not subject.strip() or not body.strip():
        raise ValueError("Email subject and body are required.")

    payload = {
        "sender": {"name": name, "email": source},
        "to": [{"email": recipient.strip()}],
        "subject": subject.strip(),
        "textContent": body,
    }
    request = Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "accept": "application/json",
            "api-key": key,
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            result: dict[str, Any] = json.loads(response.read().decode("utf-8") or "{}")
    except HTTPError as exc:
        # Do not include request headers or credentials in diagnostic output.
        detail = exc.read().decode("utf-8", errors="replace")[:800]
        raise RuntimeError(f"Brevo rejected the email (HTTP {exc.code}): {detail}") from None
    except URLError as exc:
        raise RuntimeError(f"Could not reach Brevo: {exc.reason}") from None
    message_id = str(result.get("messageId", ""))
    if not message_id:
        raise RuntimeError("Brevo response did not contain a messageId.")
    return {"message_id": message_id, "thread_id": ""}


def main() -> int:
    import argparse
    from dotenv import load_dotenv
    load_dotenv()
    parser = argparse.ArgumentParser(description="Send one Kadhoviyam Brevo test email.")
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--recipient", default=os.getenv("KADHOVIYAM_NOTIFICATION_EMAIL", ""))
    args = parser.parse_args()
    if not args.test:
        parser.error("Use --test to send one real test email.")
    result = send_email_brevo(
        recipient=args.recipient,
        subject="Kadhoviyam · Brevo connection test",
        body="Brevo is connected to your local Kadhoviyam production project.\n\nThis is a test notification.",
    )
    print(f"Brevo accepted the test email. Message ID: {result['message_id']}")
    print("Check the recipient inbox and spam folder to confirm delivery.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
