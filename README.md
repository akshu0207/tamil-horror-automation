# Tamil Horror AI Director

A Tamil-first autonomous horror production toolkit. The Director plans original episodes, builds character and shot continuity, exports animation prompts, generates Tamil narration, assembles Shorts and a weekly compilation, and holds publishing until the creator reviews the finished videos.

## Current production boundary

- Creative planning, screenplay, direction, production blueprint, character bibles, and Kling shot-package export are local.
- The default animation adapter is a **manual Kling handoff**. It does not log in, submit jobs, spend credits, poll, or download.
- Still-image generation currently exports reference-aware prompts and placeholder SVGs. It does not claim those SVGs are final cinematic artwork.
- Tamil narration uses the configured Edge TTS provider.
- Final MP4 rendering requires the actual downloaded shot clips and a valid source-rights policy.
- YouTube upload is not automatic. The final MP4 review and explicit publishing approval remain the only creator checkpoint.
- No paid provider or credit spend is triggered implicitly.

## Setup

Use Python 3.11+ (CI currently verifies Python 3.12).

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
```

The deterministic offline provider is available for development and tests:

```powershell
python -m modules.production_manager.director_cli --provider offline --character aathirai
```

## OpenAI creative provider (paid API; opt-in only)

The default creative model is `gpt-6.2-sol`. ChatGPT subscription access does not include API credits; API usage is billed separately. The repository does not send a request until the API key is configured and the explicit paid-usage opt-in is enabled.

```powershell
$env:OPENAI_API_KEY = "YOUR_API_KEY"
$env:OPENAI_ALLOW_PAID_USAGE = "true"
$env:OPENAI_MODEL = "gpt-6.2-sol"
$env:OPENAI_MONTHLY_BUDGET_USD = "5.00"
$env:OPENAI_MAX_OUTPUT_TOKENS = "12000"
python -m modules.production_manager.director_cli --provider openai --character aathirai
```

Budget safeguards:
- Local monthly usage ledger: `data/openai_usage.sqlite3`.
- Default application budget: USD $5.00 per UTC calendar month (roughly the agreed ₹500 ceiling before any taxes or currency/payment charges; exchange rates vary).
- Every request is preflighted using a deliberately conservative UTF-8 byte-count input estimate plus the configured maximum output tokens.
- Actual API token usage is recorded after each response; if usage metadata is missing, the ledger records the conservative estimate.
- The provider itself checks `OPENAI_ALLOW_PAID_USAGE=true` before every network request, so direct Python use cannot bypass the paid-usage opt-in.
- Requests for models without a configured, verified standard price are blocked.
- The output limit defaults to 12,000 tokens per request.
- This local guard is a safety layer, not an exact invoice or a substitute for setting a hard monthly spend limit in the OpenAI Platform. It is intended for the project's sequential CLI workflow; do not run multiple concurrent paid CLI processes against the same budget.

The model's current standard short-context rates are maintained in `modules/director/usage_budget.py`. Verify current pricing before changing them: https://developers.openai.com/api/docs/pricing

## Prepare the first pilot

Use Aathirai as the canonical lead. The Director autonomously creates the supporting cast and their character bibles. New characters do not require manual approval.

The command prints:
- the episode title and scene count;
- the production artifact path under `output/production`;
- the Kling package path under `output/kling`;
- machine-stage results and any blockers.

The existing Aathirai reference image is reused when present.

## Generate the motion clips

Open the exported Kling package in the Kling website and generate the listed shots using the package's prompts and character references. The manual handoff is intentional: this repository does not assume a supported Kling API or spend credits.

Download the clips and place them in `input/kling`, naming each file with its exact `shot_id` from the package. Do not rename shots approximately; the importer matches stable IDs.

## Finish the pilot

Run the finalizer with the exact artifact and package paths printed by the prepare command:

```powershell
python -m modules.production_manager.complete_episode --artifact "output/production/<artifact>.json" --package "output/kling/<package>.json" --inbox input/kling --rights-file config/source-rights.json
```

On the first run, it creates a source-rights template and stops before rendering. Review the current terms for each source provider once and complete the template with evidence-supported details. This is a one-time source-policy setup, not a per-episode creative approval. Never claim commercial rights without checking the applicable terms.

After the policy is complete and all clips are present, rerun the same command. It generates narration/subtitles, renders five Shorts and a weekend compilation, runs technical QC, and creates a final-review report. If a required clip is missing, it reports the exact missing shot IDs.

## Human checkpoint

Only review the completed MP4s. No manual script, dialogue, character, shot, or intermediate production approval is requested. Publishing is not performed by the finalizer.

## Tests

```powershell
python -m pytest -q
```

The test suite covers offline planning, provider contracts and production workflows. A green test suite does not prove that OpenAI API access/credits, Edge TTS network access, Kling website generation, or a real-world monetized-use license is available; those are environment/provider checks.
