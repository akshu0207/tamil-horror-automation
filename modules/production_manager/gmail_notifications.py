"""Gmail OAuth and SMTP senders for Kadhoviyam production notifications."""
from __future__ import annotations
import argparse, base64, mimetypes, os, smtplib, ssl
from email.message import EmailMessage
from pathlib import Path
from typing import Any

GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"

def build_gmail_service(client_secrets_file="secrets/youtube-client-secret.json", token_file="secrets/gmail-send-token.json") -> Any:
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError("Install Gmail OAuth dependencies: pip install -r requirements-gmail.txt") from exc
    client_path, token_path = Path(client_secrets_file), Path(token_file)
    if not client_path.is_file():
        raise FileNotFoundError(f"OAuth client JSON not found: {client_path}")
    scopes = [GMAIL_SEND_SCOPE]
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
        flow = InstalledAppFlow.from_client_secrets_file(str(client_path), scopes)
        credentials = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(credentials.to_json(), encoding="utf-8")
    try:
        token_path.chmod(0o600)
    except OSError:
        pass
    return build("gmail", "v1", credentials=credentials, cache_discovery=False)

def send_email(service: Any, *, recipient: str, subject: str, body: str, attachment_path: str | None = None) -> dict[str, str]:
    if not recipient or "@" not in recipient:
        raise ValueError("A valid notification recipient email is required.")
    if not subject.strip() or not body.strip():
        raise ValueError("Email subject and body are required.")
    message = EmailMessage()
    message["To"], message["Subject"] = recipient, subject.strip()
    message.set_content(body)
    if attachment_path:
        attachment = Path(attachment_path)
        if not attachment.is_file():
            raise FileNotFoundError(f"Email attachment not found: {attachment}")
        if attachment.stat().st_size > 18 * 1024 * 1024:
            raise ValueError("Video preview is larger than the 18 MB email attachment limit.")
        mime_type, _ = mimetypes.guess_type(attachment.name)
        maintype, subtype = (mime_type or "application/octet-stream").split("/", 1)
        message.add_attachment(attachment.read_bytes(), maintype=maintype, subtype=subtype, filename=attachment.name)
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
    result = service.users().messages().send(userId="me", body={"raw": raw}).execute()
    return {"message_id": str(result.get("id", "")), "thread_id": str(result.get("threadId", ""))}

def send_email_smtp(
    *, recipient: str, subject: str, body: str,
    sender: str | None = None, app_password: str | None = None,
) -> dict[str, str]:
    """Send through Gmail SMTP using a local Google App Password (no OAuth client JSON)."""
    from email.utils import make_msgid
    from dotenv import load_dotenv
    load_dotenv()
    source = (sender or os.getenv("KADHOVIYAM_GMAIL_ADDRESS") or recipient).strip()
    password = (app_password or os.getenv("KADHOVIYAM_GMAIL_APP_PASSWORD", "")).replace(" ", "").strip()
    if not source or "@" not in source or not recipient or "@" not in recipient:
        raise ValueError("Valid Gmail sender and notification recipient addresses are required.")
    if not password:
        raise RuntimeError("Set KADHOVIYAM_GMAIL_APP_PASSWORD in your local .env file.")
    if not subject.strip() or not body.strip():
        raise ValueError("Email subject and body are required.")
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = source, recipient, subject.strip()
    message["Message-ID"] = make_msgid()
    message.set_content(body)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=30) as server:
        server.login(source, password)
        server.send_message(message)
    return {"message_id": message["Message-ID"], "thread_id": ""}


def send_pipeline_notification(event: str, *, details: str, recipient: str | None = None, service: Any | None = None) -> dict[str, str]:
    from dotenv import load_dotenv
    load_dotenv()
    target = (recipient or os.getenv("KADHOVIYAM_NOTIFICATION_EMAIL", "")).strip()
    if not target:
        raise RuntimeError("Set KADHOVIYAM_NOTIFICATION_EMAIL in your local .env file.")
    if service is None:
        service = build_gmail_service()
    label = event.replace("_", " ").strip().title()
    return send_email(service, recipient=target, subject=f"Kadhoviyam · {label}",
                      body=f"Kadhoviyam production update\n\nEvent: {label}\n\n{details.strip()}\n")

def send_review_preview_notification(
    *, review_id: int, title: str, video_path: str, thumbnail_path: str = "",
    recipient: str | None = None, service: Any | None = None,
) -> dict[str, str]:
    """Email the completed video as an attachment for the creator's review."""
    from dotenv import load_dotenv
    load_dotenv()
    target = (recipient or os.getenv("KADHOVIYAM_NOTIFICATION_EMAIL", "")).strip()
    if not target:
        raise RuntimeError("Set KADHOVIYAM_NOTIFICATION_EMAIL in your local .env file.")
    video = Path(video_path)
    if not video.is_file():
        raise FileNotFoundError(f"Finished video was not found: {video}")
    if video.stat().st_size > 18 * 1024 * 1024:
        raise ValueError("Video preview is larger than 18 MB; use the Creator Studio dashboard to review this file.")
    if service is None:
        service = build_gmail_service()
    body = (
        f"A finished Kadhoviyam video is ready for your approval.\\n\\n"
        f"Review ID: {review_id}\\nTitle: {title}\\n"
        f"Decision: Open Creator Studio at http://127.0.0.1:8765 and approve or reject the pending review.\\n\\n"
        "The MP4 preview is attached. Approval is not automatic from this email; "
        "please record your decision in Creator Studio."
    )
    return send_email(
        service, recipient=target, subject=f"Kadhoviyam · Video ready for review · {title}",
        body=body, attachment_path=str(video),
    )


def main() -> int:
    from dotenv import load_dotenv
    load_dotenv()
    parser = argparse.ArgumentParser(description="Authorise Gmail and send a Kadhoviyam test notification.")
    parser.add_argument("--client-secrets", default="secrets/youtube-client-secret.json")
    parser.add_argument("--token-file", default="secrets/gmail-send-token.json")
    parser.add_argument("--recipient", default=os.getenv("KADHOVIYAM_NOTIFICATION_EMAIL", ""))
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    if not args.test:
        parser.error("Use --test to send a single test email after OAuth consent.")
    service = build_gmail_service(args.client_secrets, args.token_file)
    result = send_email(service, recipient=args.recipient, subject="Kadhoviyam · Gmail connection test",
                        body="Gmail OAuth is connected to your local Kadhoviyam production project.\n\nThis is a test notification.")
    print(f"Test email accepted by Gmail. Message ID: {result['message_id']}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
