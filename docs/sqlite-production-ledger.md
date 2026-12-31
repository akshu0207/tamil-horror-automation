# SQLite Production Ledger

The first persistence layer for AI Director is a local SQLite database. It uses only
the Python standard library and creates the database directory automatically.

## Quick start

```python
from datetime import date
from modules.production_manager.store import ProductionStore

store = ProductionStore("data/production.db")

# Only enter a balance you have checked in the live provider account.
store.record_budget(
    "2027-01",
    66,
    credits_expire_on=date(2027, 1, 31),
    verified=True,
    notes="Balance manually checked in Kling account",
)

episode_id = store.create_episode("ep-001", "ஆதிரை: அந்த வீடு விழித்தது")

# A weekday Short and weekend compilation can point to the same footage group.
store.add_content_item(
    episode_id, "ep-001-short-01", "short", "The first warning",
    source_footage_group="ep-001-week-01",
)
store.add_content_item(
    episode_id, "ep-001-weekend", "compilation", "The weekly episode",
    source_footage_group="ep-001-week-01",
)

store.add_shot(episode_id, "ep-001-shot-01", "Aathirai hears a sound", 30)

# Generation history requires a recorded human approval.
store.request_approval("generate", "ep-001-shot-01")
store.decide_approval("generate", "ep-001-shot-01", approved=True)
# Record only after the creator has manually completed the provider action.
store.record_generation(
    "ep-001-shot-01", provider="kling", credits_spent=30,
    status="completed", asset_path="assets/generated/shot-01.mp4",
)

print(store.dashboard_snapshot())
```

## Stored records

- `monthly_budgets`: manually verified provider balance, expiry and reserve.
- `episodes`: episode identity and lifecycle status.
- `content_items`: Shorts and compilations linked to a shared footage group.
- `shots`: planned shot descriptions and estimated credits.
- `approvals`: explicit pending/approved/rejected decisions.
- `generations`: observed generation jobs, spend and local asset paths.
- `footage_assets`: imported media and rights-review status.
- `audit_events`: append-only event history for traceability.

## Safety and current scope

- No network calls, provider authentication, Kling generation, credit spending,
  YouTube publishing, comment replies or moderation are performed by this module.
- A budget is rejected unless the caller explicitly marks the account-observed
  balance as verified. The application cannot independently verify that claim yet.
- A generation record requires an approved `generate` approval for that shot.
  This is an application-level guard, not a provider-side spending lock.
- Imported media defaults to `unverified` rights status. Do not treat an imported
  file as commercially cleared until its license/provenance is checked.
- Back up `data/production.db`; it is local project state and should not be
  committed to Git. Keep credentials and provider tokens outside this database.
- The dashboard snapshot is a read model for the next dashboard milestone; a
  graphical dashboard and scheduled sync are not implemented yet.
