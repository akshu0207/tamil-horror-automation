# Release calendar budget advisor

The Production Manager can compare the weekly release calendar with the
Google Flow monthly forecast. It reports whether each forecast week has a complete
five-Short plus one-compilation calendar and whether the saved verified
balance funds that week.

## Dashboard API

Start the local dashboard, save a manually verified balance and create weekly
release plans first. Then request:

```text
http://127.0.0.1:8765/api/release-advice?start_date=2027-01-04&days=28&credits_per_generation=30&unique_clips_per_week=5&attempts_per_clip=2
```

Use the exact current cost displayed by Google Flow for the model and settings.
The start date must fall in the month of the saved balance. The default
reserve comes from that saved balance and is never allocated.

## Calendar statuses

- `calendar_funded`: complete release calendar and a fully funded forecast week.
- `release_plan_unfunded`: calendar exists but the week is not funded.
- `incomplete_release_calendar`: fewer than five Shorts or no compilation.
- `no_release_plan`: no scheduled items in that forecast week.

A funded status is not a publish approval. Scripts, continuity, asset rights,
audio, edit quality and human approval still need review. The endpoint is
read/plan-only; it never calls Google Flow or YouTube.
