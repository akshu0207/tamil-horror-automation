# Kadhoviyam email notifications

The local notification outbox sends only important events:

- Finished videos ready for your final review (one summary per episode).
- YouTube private upload success or failure / missing OAuth setup.
- Production blockers that need attention.
- A known Google Flow balance at or below the configured low-credit threshold.

Routine progress, successful tests, and ordinary dashboard refreshes do not send email.

## Recommended setup: Gmail App Password (no Google Cloud project)

1. Use the dedicated channel Gmail account: kadhoviyam@gmail.com.
2. In that Google Account, enable 2-Step Verification if it is not already enabled.
3. If Google offers App passwords for the account, create one for Kadhoviyam. App Passwords are not available for every account or security configuration.
4. Copy .env.example to .env if you have not already done so.
5. Set these values in your local, git-ignored .env:

~~~dotenv
KADHOVIYAM_NOTIFICATION_EMAIL=kadhoviyam@gmail.com
KADHOVIYAM_GMAIL_ADDRESS=kadhoviyam@gmail.com
KADHOVIYAM_GMAIL_APP_PASSWORD=your-16-character-app-password
KADHOVIYAM_FLOW_LOW_CREDITS_THRESHOLD=12
~~~

Use the App Password, not the normal Gmail password. Do not paste it into ChatGPT, terminal screenshots, GitHub, or source files. The sender strips spaces from a copied App Password before connecting to Gmail SMTP over SSL.

If App passwords are unavailable for this account, the existing Gmail API OAuth sender remains available as an alternative. It requires the local OAuth client JSON and Gmail API authorization; no credentials or tokens belong in Git.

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
