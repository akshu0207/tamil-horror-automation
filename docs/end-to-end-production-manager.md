# AI Director: End-to-end Production Manager

## Product objective

Coordinate original episodic Tamil horror from story development through production, publishing approval, and audience learning. The system is a production assistant, not an unattended publisher: screenplay, rights, animation spend, and public release remain approval-gated.

## Weekly format

One weekly story is planned as one source-footage package. The editor derives up to five connected weekday Shorts from that package and assembles a weekend full episode with connective material and a next-week hook. Shorts and compilation reuse footage; do not budget them as six independent animation projects. A release week is marked funded only when the unique-shot budget is covered. Otherwise the system moves to production/buffer mode and does not invent an upload commitment.

## Kling credit policy and operating rules

Kling's official VIDEO 3.0 and VIDEO 3.0 Omni guides publish model-specific per-second rates. For VIDEO 3.0, the guide lists 720p at 6 credits/second without native audio and 9 credits/second with native audio; 1080p at 8 and 12 credits/second respectively. Omni has separate rates, including higher rates with video references. The live generation panel remains authoritative for the selected account and options. Kling's membership/FAQ information distinguishes monthly free credits for non-subscribers (claim on login; validity 31 days; amount not published) from daily bonus credits for subscribers (expire at midnight). Third-party account observations of 66 credits are not a guaranteed allowance. Therefore:

1. Never hardcode a presumed free monthly credit grant (including old promotional balances).
2. At the beginning of each planning cycle, record the balance shown in the user's Kling workspace, credit category/source, expiry date, selected model, resolution, duration, audio/reference options, and exact displayed generation cost.
3. Run one approved test shot before scaling. Record actual credits charged and quality result.
4. Estimate retries explicitly and protect a reserve. Do not generate until the user approves the shot package and estimated spend.
5. Recheck the live generation panel before every submission. The manual Kling adapter currently exports prompts only; it does not call Kling, authenticate, spend credits, or download output. VIDEO 3.0's official guide lists native dialogue languages as Chinese, English, Japanese, Korean and Spanish; Tamil is not listed and other languages may be translated to English. For Tamil horror, generate silent footage (VIDEO 3.0 no-native-audio 720p is listed at 6 credits/second) and create the Tamil voice track separately, unless the current Kling interface explicitly confirms Tamil support for the chosen model.
6. Check current plan terms and rights before monetization. Kling's official credit guide states that Basic generated content is not for commercial use, while paid-plan commercial-use terms and access must be checked against current terms for the actual account. Do not assume a free output is cleared for monetized publication.

The initial `modules/production_manager/kling_budget.py` planner takes verified balance, expiry, per-generation cost, unique weekly shot count, retries, and reserve as inputs. It returns a conservative month plan and only funds complete release weeks. Values must come from the user's account, not a generic web estimate.


### Illustrative 30-day free-credit schedule (not a promised allowance)

Kling's non-subscriber monthly credit amount is not published. A recent third-party account observation reported 66 credits, but this is not guaranteed and must never be hardcoded. If the signed-in account currently shows 66 credits and the chosen generation panel matches the official VIDEO 3.0 rate of 6 credits/second for 720p without native audio, then a 5-second silent shot costs 30 credits. With a 15% reserve (9 credits), the conservative budget funds **one** such shot, not a weekly batch of Shorts. Two such shots cost 60 credits and would breach that reserve.

For that low-credit scenario, use this month as a quality pilot:
- Days 1–7: finish the full story, dialogue, shot plan, character/location references, still frames and rights checks. Spend zero Kling credits.
- Days 8–14: approve one high-value 5-second shot (for example, Aathirai's first unmistakable supernatural encounter); generate it once after checking the live cost.
- Days 15–21: edit the shot with original stills, restrained 2D camera moves, Tamil narration, ambience and sound design. Do not regenerate unless the result is unusable and the user explicitly approves spending the reserve.
- Days 22–30: assemble and quality-check a pilot. Publish only if the finished result meets the channel's quality and commercial-rights requirements. Otherwise keep it private and use the month to improve the pipeline.

This is a production-development month, not a promise of five Shorts plus a weekend film. A recurring 5-Shorts-plus-weekend release cadence requires substantially more verified footage capacity or a different repeatable animation method. The planner should recalculate whenever the account balance, expiry, model, resolution, duration, audio, reference mode or displayed cost changes.

## Production workflow

1. Story room: original concept, series arc, Tamil screenplay, character canon and continuity.
2. Director: scene breakdown, shot list, camera, performance, lighting, sound and aspect-ratio requirements.
3. Preflight: originality review, character consistency, asset audit, provenance/rights review, runtime and shot-cost estimate.
4. Approval gate: user approves screenplay, shot package and budget. No generation or spend before approval.
5. Animation: export Kling manual package; user generates in Kling; import resulting clips and record model/settings/actual cost.
6. Post-production: Tamil voice, licensed/original music and SFX, captions, transitions, vertical Shorts and weekend episode masters.
7. Quality control: inspect audio levels, Tamil text/subtitles, continuity, framing, black frames, clipping, rights records and final export.
8. Packaging: propose title, description, thumbnail brief, hashtags, pinned comment and schedule. User approves before upload.
9. Audience intelligence: collect video statistics, comments and supported Analytics reports; classify feedback; produce evidence-backed experiments for the next cycle.

## YouTube connection

Use OAuth 2.0 and least-privilege read-only access first. The current adapter uses `youtube.readonly` and `yt-analytics.readonly` for private channel identity and analytics. Public published comments are read through a separate Data API key service, avoiding the broader `youtube.force-ssl` OAuth scope. Held-for-review comments and private/unlisted comment access are deliberately out of scope for the first release.

- YouTube Data API v3: channel/video metadata, public counters, and published comment threads/replies. `commentThreads.list` returns a limited number of replies (up to five); use `comments.list` with the parent ID to fetch all replies when needed. Comment moderation or replying is a separate write permission and is not implemented.
- YouTube Analytics API: per-video/channel metrics such as views, engaged views, watch time, average view duration/percentage, likes, comments, shares, subscribers gained/lost, and traffic-source reports where supported.
- YouTube Reporting API: bulk reports, including reach reports for thumbnail impressions and click-through rate. Not every reach metric applies to every Shorts surface.
- Analytics data is not instantaneous; Google's documentation says targeted Analytics data commonly has 48–72 hours of processing latency. Use Data API video statistics for fresher public counters and label the source/time of every metric.

The manager should explain underperformance with evidence, not guess:
- Packaging hypothesis: thumbnail impressions and CTR where those metrics apply.
- Opening hypothesis: early audience retention and average view percentage.
- Audience mismatch hypothesis: traffic sources, geography/language and viewer feedback.
- Story/character hypothesis: recurring comment themes, requests, confusion and sentiment.
- Conversion hypothesis: subscribers gained per video and return-viewer trends where available.

Do not promise a view count, claim hashtags guarantee reach, or label correlation as causation. Recommendations should cite the relevant video, date range, metric and sample size, and propose one test at a time.

## Delivery phases

- Phase 1 — Budget foundation: verified Kling balance/cost inputs, expiry-aware 30-day plan, reserve and no-credit-spend export. Initial planner tests passed in the user's local full suite (197 tests); later YouTube adapter and diagnostics tests still need local verification.
- Phase 2 — Production manager: persistent production calendar, shot-level cost ledger, approval records, import checklist, render queue and weekly episode packaging.
- Phase 3 — YouTube read-only integration: OAuth setup, channel/video sync, comments/replies ingestion, analytics and Reporting API adapters, local SQLite cache.
- Phase 4 — Audience analyst: retention/CTR/traffic-source/comment analysis, evidence-backed weekly report and test recommendations.
- Phase 5 — Publishing workflow: upload/scheduling metadata and thumbnail package; publishing and comment replies remain explicit approval actions.
- Phase 6 — Dashboard and automation: local lightweight dashboard, scheduled refresh, alerts, audit logs, recovery and end-to-end integration tests.

## Current limitations

This repository already has screenplay/direction/asset audit foundations and a manual Kling prompt exporter. The offline screenplay provider is a deterministic scaffold, not a finished creative writer. The production manager and YouTube integration are not yet complete. A read-only OAuth/API adapter, public comment retrieval, public video counters, analytics query adapter, and evidence-based diagnostics are now scaffolded; they still need local tests, real Google Cloud OAuth/API-key setup, database persistence, sync scheduling, and dashboard integration. Do not describe the project as fully autonomous until each phase is implemented, tested against real account data, and reviewed.


## Verified Kling production references (reviewed 2026-12-31)

- [Kling VIDEO 3.0 Model User Guide](https://kling.ai/quickstart/klingai-video-3-model-user-guide): 3–15 second generation; 720p/1080p cost rates; Element reference; supported native dialogue languages.
- [Kling VIDEO 3.0 Omni Guide](https://kling.ai/quickstart/klingai-video-3-omni-model-user-guide): Omni reference limits and separate cost rates for video-reference workflows.
- [Kling AI Terms of Paid Service](https://kling.ai/docs/payment-policy): membership benefits, monthly credits, and paid-member commercial-use terms.
- [Free-credit amount caveat](https://no-lang.com/en/learn/kling-ai-free-tier-2026): secondary observation that the non-subscriber monthly credit amount is not published and 66 credits is an observed account amount, not a promise. Always trust the signed-in account display.

**Tamil production consequence:** keep Kling native audio off for Tamil dialogue shots unless the selected model explicitly supports Tamil in the current UI. The director should budget external Tamil narration/dialogue and sound design separately.


### Local YouTube connection setup (read-only)

1. In Google Cloud Console, create/select a project and enable YouTube Data API v3 and YouTube Analytics API.
2. Create a desktop OAuth client for the channel-owner connection and download its client JSON to `secrets/youtube-client-secret.json`. Do not commit this file.
3. Create a restricted YouTube Data API key for public published comment reads. Store it in the local `.env`; do not commit it.
4. Install the optional integration dependencies: `pip install -r requirements-youtube.txt`.
5. Run the OAuth adapter locally; its token is stored under `data/youtube-token.json`, which is gitignored. Use only the scopes declared in `youtube_api.py`.
6. The first release reads public video comments and channel analytics. It does not upload, schedule, reply, delete or moderate content.
