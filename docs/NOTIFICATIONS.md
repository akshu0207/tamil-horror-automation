# Kadhoviyam email notifications

The local notification outbox sends only important events:

- Finished videos ready for your final review (one summary per episode).
- YouTube private upload success or failure / missing OAuth setup.
- Production blockers that need attention.
- A known Google Flow balance at or below the configured low-credit threshold.

Routine progress, successful tests, and ordinary dashboard refreshes do not send email.

## Recommended setup: Brevo (no Google Cloud or Gmail password)

1. Create a Brevo account and verify the sender address you want to send from.
2. In Brevo, open **Settings → SMTP & API → API Keys** and create an API key.
3. Add the key only to your local, git-ignored `.env` file:

~~~dotenv
KADHOVIYAM_NOTIFICATION_EMAIL=kadhoviyam@gmail.com
KADHOVIYAM_GMAIL_ADDRESS=kadhoviyam@gmail.com
BREVO_API_KEY=your_brevo_api_key
BREVO_SENDER_EMAIL=kadhoviyam@gmail.com
BREVO_SENDER_NAME=Kadhoviyam
KADHOVIYAM_FLOW_LOW_CREDITS_THRESHOLD=12
~~~

The sender address must be verified in Brevo. The API key is not a Gmail password or SMTP password. Never paste it into ChatGPT, terminal screenshots, GitHub, or source files.

When `BREVO_API_KEY` is configured, the durable notification outbox uses Brevo first. Existing Gmail App Password and Gmail OAuth delivery remain available as fallbacks when Brevo is not configured. Your regular Gmail password is not used.

To send one real test message from the local project after adding the key, run:

~~~powershell
python -m modules.production_manager.brevo_notifications --test
~~~

A returned Brevo message ID means Brevo accepted the request; check Gmail Inbox and Spam to confirm delivery. Do not use Brevo sandbox mode for this delivery test because sandbox mode intentionally sends no email.

## Retry and inspect

Start the local dashboard and open the **Email notification centre**. Choose **Retry pending email alerts** after configuring the local .env. You can also inspect or retry from PowerShell:

~~~powershell
python -m modules.production_manager.notification_outbox --list
python -m modules.production_manager.notification_outbox
~~~

Notifications are stored in data/production.db before delivery. A missing recipient, App Password, OAuth client or network connection leaves an alert pending; it does not stop rendering or uploads. The dashboard shows the pending count and the latest event.

## Low-credit behaviour

The dashboard performs a read-only Flow balance check when it opens and whenever **Refresh live balance** is clicked. If a known balance is at or below KADHOVIYAM_FLOW_LOW_CREDITS_THRESHOLD (default 12), one alert is queued for that profile/balance. Unknown balances and authentication errors are never treated as zero. This is not a background monitor while the computer/dashboard is closed.

## Privacy and reliability

- Email bodies contain event summaries and review IDs, not raw YouTube comments or API keys.
- The local Creator Studio URL is only reachable on the production computer; it is not a public approval link.
- Notifications are best-effort email. A sent record means Gmail accepted the message, not that the recipient opened it.
- The outbox deduplicates repeated event keys and keeps pending alerts for manual retry.
