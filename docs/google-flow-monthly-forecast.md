# Google Flow monthly forecast

The forecast command plans against the **latest balance manually verified and saved**
in the local Production Desk. It does not log in to Google Flow, read account credits,
submit jobs, spend credits, or download videos.

## 1. Record the live balance

Start the dashboard:

```powershell
python -m modules.production_manager.dashboard
```

Open http://127.0.0.1:8765 and save the exact credits, expiry date, and reserve
shown by your Google Flow account. The balance must be marked as checked. If the
expiry date is unknown, the forecast intentionally refuses to guess.

## 2. Generate the forecast

Use the exact per-generation cost shown in Google Flow for the model, duration,
resolution, and audio settings you intend to use. The number of unique clips
is the source footage needed for one week's Shorts and compilation; reused
footage is counted once.

```powershell
python -m modules.production_manager.google-flow_forecast `
  --start-date 2027-01-01 `
  --credits-per-generation 30 `
  --unique-clips-per-week 5 `
  --attempts-per-clip 2
```

The planning window defaults to the remaining days in that calendar month.
Use `--days 7` to forecast a shorter window. The command emits JSON with
week-by-week funding status, reserve, assumptions, and warnings.

## Planning rules

- No universal free-credit allowance is assumed; enter the balance visible in
  the account.
- Credit cost is an input and must be rechecked in Google Flow before each generation.
- The reserve is never allocated to planned production.
- Retries multiply the estimated cost per unique clip.
- A complete release week is funded only when the full seven-day period is
  inside the recorded credit-validity window and the budget covers all clips.
- Five weekday Shorts and the weekend compilation reuse one source-footage set.
  They are not treated as six separate video-generation budgets.
- Unfunded weeks remain production-only; the forecast does not recommend
  rushing low-quality uploads to meet a schedule.

This is a planning estimate, not a provider quote or guarantee. Commercial-use
rights and the current Google Flow terms must be checked separately before monetised
publication.
