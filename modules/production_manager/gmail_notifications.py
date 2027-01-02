"""Gmail OAuth sender for Kadhoviyam production notifications."""
from __future__ import annotations
import argparse, base64, os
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

def send_email(service: Any, *, recipient: str, subject: str, body: str) -> dict[str, str]:
    if not recipient or "@" not in recipient:
        raise ValueError("A valid notification recipient email is required.")
    if not subject.strip() or not body.strip():
        raise ValueError("Email subject and body are required.")
    message = EmailMessage()
    message["To"], message["Subject"] = recipient, subject.strip()
    message.set_content(body)
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
    result = service.users().messages().send(userId="me", body={"raw": raw}).execute()
    return {"message_id": str(result.get("id", "")), "thread_id": str(result.get("threadId", ""))}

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
