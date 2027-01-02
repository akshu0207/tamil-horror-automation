# AI Director local dashboard and YouTube intelligence

## Start the local Production Desk

From the repository root:

```powershell
python -m modules.production_manager.dashboard
```

Open `http://127.0.0.1:8765` in your browser. The dashboard binds to loopback
only. It displays production record counts and recent activity, lets you create
a six-piece weekly calendar (five connected weekday Shorts and one weekend
compilation), estimate shots and credits, record a manually verified Google Flow credit balance, register existing local
media with SHA-256 provenance, and request/decide human generation approvals. The
Director pipeline panel shows the latest episode recorded in the production ledger,
its current pipeline status, and aggregate shot, footage and generation counts. The
credit advisor is labelled for Google Flow; balances and per-clip quotes are entered
manually and are never fetched or spent by the dashboard.

The weekly calendar reuses one footage-group ID across all six planned items. Enter optional shot estimates one per line as `shot-key | description | credits`; the dashboard stores them for approval and later generation tracking.
It does not assert that six uploads are affordable: the credit planner remains
the authority for generation capacity. No footage is generated or published.

Stop the dashboard with Ctrl+C.


## Run the Director planning pipeline

```powershell
python -m modules.production_manager.director_cli --provider offline --character aathirai
```

The command runs concept, screenplay, narrative review, direction and production
blueprint stages, then records the episode and shot plan in the same local
Production Manager database. It writes a JSON run artefact under
`output/production/`.

The default offline concept and screenplay providers are deterministic
development scaffolds, not a finished AI writer or a release-ready Tamil
screenplay. The run remains blocked from animation export until the asset audit
is ready and the creator explicitly approves export. Shot credit estimates are
left pending rather than guessed.

## YouTube read-only sync

The API adapter and sync service support channel video inventory, public
statistics, owner-only Analytics metrics, optional public published comments,
format-matched peer comparisons, and a JSON report. The service is deliberately
read-only.

1. Create a Google Cloud project and enable YouTube Data API v3 and YouTube
   Analytics API.
2. Create a Desktop OAuth client and save it as
   `secrets/youtube-client-secret.json`.
3. Optionally create a Data API key for reading public published comments.
   Put it in a local `.env` file as `YOUTUBE_API_KEY=...`.
4. Install the optional dependencies:

   ```powershell
   pip install -r requirements-youtube.txt
   ```

5. Run an explicit sync (first run opens Google OAuth consent):

   ```powershell
   python -m modules.production_manager.youtube_cli --start-date 2026-12-01 --end-date 2026-12-31
   ```

   Set dates to the reporting window you actually want. The example dates are
   illustrative. To skip comments, pass `--comments-limit 0`. Comments use a
   separate API key; OAuth is not expanded to comment moderation scopes.

6. Review `output/youtube/latest-sync.json` and the persisted local database.

The sync defaults to the latest 30 channel videos and fetches comments for at
most five videos when a public API key is configured. This is intentionally
bounded to control API quota. Increase limits only after checking current
Google quota costs and channel size.



## YouTube metadata drafts

The dashboard can draft a title, description, relevant hashtags, tags, thumbnail
brief and pinned-comment suggestion from creator-supplied episode facts. It
does not scrape trends or promise reach. Keep hashtags relevant to the actual
story; they are descriptive metadata, not a distribution guarantee. All
metadata and pinned comments remain drafts for human review.

## Optional daily sync on Windows

First complete one manual sync so Google OAuth consent and the local refresh token
are established. Then, from the repository root, register a daily Windows Task
Scheduler job:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\register_youtube_sync_task.ps1 -StartTime "09:00"
```

The task runs under the current interactive Windows user, uses the rolling
28-day window ending yesterday, and writes logs to `logs/youtube-sync.log`.
The user must be signed in for the interactive task to run. The schedule is
optional and is not created automatically by installing the project.

Remove it with:

```powershell
Unregister-ScheduledTask -TaskName "AI Director YouTube Read-only Sync" -Confirm:$false
```

This scheduled task only reads YouTube data and writes local reports. It does
not publish videos or respond to viewers.

## How diagnosis works

- Duration is used only to label short-form candidates (up to 180 seconds) versus long-form candidates. The API response used here does not provide reliable aspect-ratio evidence, so confirm whether a candidate is actually a Short before drawing conclusions.
- Average viewed percentage is compared only when at least three peer videos
  of the same format have Analytics data for the same date range.
- The current adapter does not populate thumbnail impressions or CTR. It must
  not label missing Shorts impressions as a thumbnail failure.
- Public counters and owner-only Analytics data are stored as separate sources.
- Comment themes are transparent Tamil/English keyword heuristics, not AI
  sentiment analysis. Read the original comments before changing a story.
- Analytics may be delayed. Recent results are provisional and should not be
  treated as final performance.

## Privacy, quota and safety

- OAuth token and client-secret files stay local and are ignored by Git.
- The report can contain video titles and public comment text. Treat it as
  personal channel data; do not commit or share it without reviewing it.
- Sync is manual and read-only. There is no automatic comment reply, moderation,
  upload, schedule, or publish action.
- The sync writes a local report and SQLite records; it does not send channel
  content to an external AI model.
- Google API quotas, available metrics, access and data processing delays are
  governed by the current Google/YouTube project settings and policies.


## Evidence-ranked growth action queue

Each sync now includes an action_plan assembled from channel-relative retention/packaging diagnostics and comment-theme counts. Measured analytics signals rank ahead of comment heuristics. Comment-derived actions are explicitly low-confidence and require reading original comments. The queue is capped and deduplicated to encourage a small number of meaningful experiments. It does not predict reach or make automatic edits.


## Creative Studio brief

The Director orchestration now attaches a `creative_brief` to each production run. It contains scene cards, a dialogue review checklist, canonical character reference and performance rules when a profile is configured, plus an episode-ending bridge and questions for planning the next instalment. Scene-role labels are editorial prompts, not an automated claim that a screenplay's structure is effective. Tamil script counts do not assess grammar or naturalness. The brief never rewrites dialogue or changes approved world canon; a human must review it.


## Creator Studio: final video review and channel outcomes

The dashboard's primary view is the Creator Studio. It separates the creator-facing
release workflow from technical production records:

- A finished-video review queue accepts a local rendered video, optional thumbnail,
  description draft, rights declaration and structured AI-check results.
- The video file is previewed in the local dashboard. Missing files cannot enter
  the queue. The creator records one final approve/reject decision and an optional
  note; decisions are retained in the local SQLite ledger.
- Approval is a review record only. It does not upload, schedule or publish a video.
  The current YouTube adapter remains read-only; publishing automation is a separate
  future integration and must enforce the approval record before any upload.
- Release roadmap dates come from the production calendar and are labelled planned.
  Published dates and YouTube links come from the channel sync, not from the plan.
- The dashboard summarizes available YouTube views, watch time, subscriber gains,
  likes, comments, average view duration and average viewed percentage. Impressions
  and click-through rate are not populated by the current adapter and are not inferred.
- AI growth experiments are shown with their source, confidence and evidence.
  They are recommendations, not guaranteed improvements or reach forecasts.

The dashboard is local-only and binds to loopback. Review media paths are stored
locally and served by review ID for preview. Do not submit private media from an
untrusted machine or expose the local dashboard to a public network.
