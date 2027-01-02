"""Durable, low-noise email notifications for important Kadhoviyam events.

Events are written to SQLite before delivery. Missing Gmail OAuth or recipient
configuration leaves the notification pending for a later retry; it never
interrupts video production or publishing.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

IMPORTANT_EVENTS = {
    "review_ready",
    "upload_success",
    "upload_failure",
    "production_attention",
    "flow_credit_warning",
}


class NotificationOutbox:
    def __init__(self, database: str | Path = "data/production.db") -> None:
        self.database = str(database)
        if self.database != ":memory:":
            Path(self.database).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS notification_outbox (
                    id INTEGER PRIMARY KEY,
                    event TEXT NOT NULL,
                    dedupe_key TEXT NOT NULL UNIQUE,
                    subject TEXT NOT NULL,
                    body TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending'
                        CHECK(status IN ('pending','sent')),
                    attempts INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT NOT NULL DEFAULT '',
                    message_id TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_notification_outbox_status ON notification_outbox(status, created_at)")

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def enqueue(self, event: str, *, subject: str, body: str, dedupe_key: str) -> int:
        if event not in IMPORTANT_EVENTS:
            raise ValueError(f"Unsupported notification event: {event}")
        if not subject.strip() or not body.strip() or not dedupe_key.strip():
            raise ValueError("subject, body and dedupe_key are required.")
        now = self._now()
        with self._connect() as db:
            db.execute(
                """INSERT OR IGNORE INTO notification_outbox
                   (event,dedupe_key,subject,body,created_at,updated_at)
                   VALUES(?,?,?,?,?,?)""",
                (event, dedupe_key.strip(), subject.strip(), body.strip(), now, now),
            )
            row = db.execute("SELECT id FROM notification_outbox WHERE dedupe_key=?", (dedupe_key.strip(),)).fetchone()
            return int(row["id"])

    def list_notifications(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT id,event,status,attempts,last_error,message_id,created_at,updated_at FROM notification_outbox ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def flush(self, *, client_secrets: str = "secrets/youtube-client-secret.json",
              token_file: str = "secrets/gmail-send-token.json", limit: int = 20) -> dict[str, Any]:
        from dotenv import load_dotenv
        load_dotenv()
        recipient = os.getenv("KADHOVIYAM_NOTIFICATION_EMAIL", "").strip()
        if not recipient:
            return {"sent": 0, "pending": self.pending_count(), "setup_required": "Set KADHOVIYAM_NOTIFICATION_EMAIL in local .env."}
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM notification_outbox WHERE status='pending' ORDER BY id LIMIT ?",
                (limit,),
            ).fetchall()
        if not rows:
            return {"sent": 0, "pending": 0, "setup_required": None}
        brevo_key = os.getenv("BREVO_SMTP_KEY", "").strip()
        brevo_login = os.getenv("BREVO_SMTP_LOGIN", "").strip()
        use_brevo_smtp = bool(brevo_key and brevo_login)
        if bool(brevo_key) != bool(brevo_login):
            message = "Set both BREVO_SMTP_LOGIN and BREVO_SMTP_KEY in .env to enable Brevo SMTP."
            self._record_error([int(row["id"]) for row in rows], message)
            return {"sent": 0, "pending": self.pending_count(), "setup_required": message}
        use_smtp = bool(os.getenv("KADHOVIYAM_GMAIL_APP_PASSWORD", "").strip())
        service = None
        if not use_brevo_smtp and not use_smtp:
            try:
                from modules.production_manager.gmail_notifications import build_gmail_service
                service = build_gmail_service(client_secrets, token_file)
            except Exception as exc:
                self._record_error([int(row["id"]) for row in rows], str(exc))
                return {"sent": 0, "pending": self.pending_count(), "setup_required": str(exc)}
        sent = 0
        for row in rows:
            try:
                if use_brevo_smtp:
                    from modules.production_manager.brevo_notifications import send_email_brevo
                    result = send_email_brevo(recipient=recipient, subject=row["subject"], body=row["body"])
                elif use_smtp:
                    from modules.production_manager.gmail_notifications import send_email_smtp
                    result = send_email_smtp(recipient=recipient, subject=row["subject"], body=row["body"])
                else:
                    from modules.production_manager.gmail_notifications import send_email
                    result = send_email(service, recipient=recipient, subject=row["subject"], body=row["body"])
                with self._connect() as db:
                    db.execute(
                        "UPDATE notification_outbox SET status='sent',attempts=attempts+1,last_error='',message_id=?,updated_at=? WHERE id=? AND status='pending'",
                        (result.get("message_id", ""), self._now(), row["id"]),
                    )
                sent += 1
            except Exception as exc:
                self._record_error([int(row["id"])], str(exc))
                break
        return {"sent": sent, "pending": self.pending_count(), "setup_required": None}

    def _record_error(self, ids: list[int], error: str) -> None:
        with self._connect() as db:
            db.executemany(
                "UPDATE notification_outbox SET attempts=attempts+1,last_error=?,updated_at=? WHERE id=? AND status='pending'",
                [(error[:1200], self._now(), item_id) for item_id in ids],
            )

    def pending_count(self) -> int:
        with self._connect() as db:
            return int(db.execute("SELECT COUNT(*) AS n FROM notification_outbox WHERE status='pending'").fetchone()["n"])


def notify_event(event: str, *, details: str, dedupe_key: str,
                 subject: str | None = None, database: str | Path = "data/production.db",
                 attempt_delivery: bool = True) -> dict[str, Any]:
    """Persist an important event, then make a best-effort email attempt."""
    label = event.replace("_", " ").strip().title()
    outbox = NotificationOutbox(database)
    notification_id = outbox.enqueue(
        event, subject=subject or f"Kadhoviyam · {label}",
        body=f"Kadhoviyam production alert\n\nEvent: {label}\n\n{details.strip()}\n",
        dedupe_key=dedupe_key,
    )
    delivery = outbox.flush(limit=1) if attempt_delivery else {
        "sent": 0, "pending": outbox.pending_count(), "setup_required": None
    }
    return {"notification_id": notification_id, **delivery}


def notify_review_ready(*, episode_id: str, review_ids: list[int], titles: list[str],
                        database: str | Path = "data/production.db") -> dict[str, Any]:
    rows = "\n".join(f"- Review #{review_id}: {title}" for review_id, title in zip(review_ids, titles))
    details = (
        f"{len(review_ids)} finished video(s) are ready for your final review.\n\n{rows}\n\n"
        "Open Creator Studio on the production computer: http://127.0.0.1:8765\n"
        "Watch each complete video and make your decision there. The local dashboard is not publicly accessible."
    )
    return notify_event(
        "review_ready", details=details, dedupe_key=f"review-ready:{episode_id}",
        subject="Kadhoviyam · Finished videos ready for your review", database=database,
    )


def notify_low_flow_credits(status: Any, *, threshold: int = 12,
                           database: str | Path = "data/production.db") -> dict[str, Any] | None:
    """Alert only on a known low balance; unknown/auth errors are never treated as zero."""
    state = status.to_dict() if hasattr(status, "to_dict") else status
    if not isinstance(state, dict) or state.get("status") != "available":
        return None
    balance = state.get("available_credits")
    if not isinstance(balance, int) or isinstance(balance, bool) or balance < 0:
        return None
    if balance > max(0, threshold):
        return None
    profile = str(state.get("profile") or "unknown")
    return notify_event(
        "flow_credit_warning",
        details=f"Google Flow profile: {profile}\\nAvailable credits: {balance}\\nAlert threshold: {max(0, threshold)}\\nThis is a read-only balance check; no credits were spent.",
        dedupe_key=f"flow-low-credits:{profile}:{balance}", database=database,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Retry pending Kadhoviyam email notifications.")
    parser.add_argument("--database", default="data/production.db")
    parser.add_argument("--client-secrets", default="secrets/youtube-client-secret.json")
    parser.add_argument("--token-file", default="secrets/gmail-send-token.json")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    outbox = NotificationOutbox(args.database)
    if args.list:
        import json
        print(json.dumps(outbox.list_notifications(), ensure_ascii=False, indent=2))
        return 0
    import json
    result = outbox.flush(client_secrets=args.client_secrets, token_file=args.token_file)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["pending"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
