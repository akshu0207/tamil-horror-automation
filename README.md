# Kadhoviyam AI Storytelling Director

An AI-assisted storytelling production toolkit, beginning with a Tamil horror pilot. The Director plans original episodes, builds character and shot continuity, exports animation prompts, generates Tamil narration, assembles Shorts and a weekly compilation, and holds publishing until the creator reviews the finished videos.

## Current production boundary

- Creative planning, screenplay, direction, production blueprint, character bibles, and Google Flow shot-package export are local.
- The Google Flow adapter executes shot prompts sequentially through the locally authenticated `gflow-cli` browser client, waits for each command to finish, and verifies the MP4 output. It is an unofficial third-party client, not a Google API. Per-shot quote caps are reserved against a conservative episode budget.
- Still-image generation currently exports reference-aware prompts and placeholder SVGs. It does not claim those SVGs are final cinematic artwork.
- Tamil narration uses the configured Edge TTS provider.
- Final MP4 rendering requires the actual downloaded shot clips and a valid source-rights policy.
- YouTube upload starts automatically as a private upload attempt only after the creator approves the completed MP4 and its policy checklist in Creator Studio. Public release is not automatic.
- Important Gmail alerts use a durable local outbox; see [notification setup](docs/NOTIFICATIONS.md). SMTP App Password delivery avoids a Google Cloud project when the account supports App passwords.
- No paid provider or credit spend is triggered implicitly.

## Aathirai visual benchmark

The first creator-selected Google Flow clip is the preferred style/performance benchmark for Aathirai. See [`assets/characters/aathirai/VIDEO_BENCHMARK.md`](assets/characters/aathirai/VIDEO_BENCHMARK.md) and the canonical character profile at `config/characters/aathirai.json`. The MP4 belongs at `assets/characters/aathirai/visual-benchmark-first-flow.mp4`; it must be copied there locally after downloading the original clip.

## Visual quality control

The visual asset pipeline now includes deterministic technical checks for rendered image files: image readability, vertical 9:16 framing, minimum resolution, exposure extremes, edge-detail/sharpness heuristics, and near-duplicate frames. Results are embedded in `visual-production-brief.json` and returned in the visual production report.

A report of `no_images_to_check` means no rendered image files were available; it is not a pass. A `review_required` result flags technical issues for regeneration or review. Semantic identity checks (face, hairstyle, outfit, and Aathirai's single braid) remain explicitly `not_assessed` by this deterministic layer; they require a vision-capable reviewer and are never falsely reported as passed.

## Aathirai visual identity lock

The Director now carries Aathirai's canonical identity constraints into every exported animation shot. Her permanent hair rule is **one single long black braid**; ambiguous image references never override that written rule. Shot prompts also identify the first creator-selected Google Flow MP4 as the preferred style/performance benchmark.

When the MP4 exists at `assets/characters/aathirai/visual-benchmark-first-flow.mp4`, the visual asset pipeline attempts to extract representative JPEG frames with the local `ffmpeg` executable. The frames are added to the provider-neutral visual-production brief alongside the approved master image. If the video or FFmpeg is unavailable, planning continues and the brief records the exact missing prerequisite.

This is reference guidance, not a guarantee of pixel-identical AI generations. Video providers must still receive the actual reference media through their supported UI/API; a local path written into a prompt does not upload the file by itself. The default workflow does not spend provider credits.

## Setup

Use Python 3.11+ (CI currently verifies Python 3.12).

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
```

Google Flow command export uses the optional third-party `gflow-cli` package. It is not an official Google API client and may stop working if Flow changes its website. Install and authenticate it separately:

```powershell
python -m pip install gflow-cli
$env:TAMIL_HORROR_FLOW_PROFILE = "default"
gflow auth status --profile default
gflow credits user --profile default
```

The status and credit checks are read-only. The production runner uses the `default` profile, submits shots sequentially, and applies a hard `--max-credits` pre-submit cap to every clip. It does not retry ambiguous billed failures.

The deterministic offline provider is available for development and tests:

```powershell
python -m modules.production_manager.director_cli --provider offline --character aathirai
```

## OpenAI creative provider (paid API; opt-in only)

The default creative model is `gpt-6.2-sol`. ChatGPT subscription access does not include API credits; API usage is billed separately. The repository does not send a request until the API key is configured and the explicit paid-usage opt-in is enabled.

Copy `.env.example` to `.env` in the repository root, then set your key locally. The Director CLI loads this file automatically (without overriding environment variables already set in your shell).

```powershell
Copy-Item .env.example .env
notepad .env
```

Keep these safety defaults initially:

```dotenv
OPENAI_ALLOW_PAID_USAGE=false
OPENAI_MONTHLY_BUDGET_USD=5.00
OPENAI_MODEL=gpt-6.2-sol
OPENAI_MAX_OUTPUT_TOKENS=12000
```

Before the first paid run, set a hard monthly spending limit in the OpenAI Platform, then change `OPENAI_ALLOW_PAID_USAGE=true` in your local `.env`. Never paste the API key into chat or commit `.env`.

```powershell
python -m modules.production_manager.director_cli --provider openai --character aathirai
```

Budget safeguards:
- Local monthly usage ledger: `data/openai_usage.sqlite3`.
- Default application budget: USD $5.00 per UTC calendar month (roughly the agreed ₹500 ceiling before any taxes or currency/payment charges; exchange rates vary).
- Every request atomically reserves its worst-case cost (conservative UTF-8 byte-count input estimate plus configured maximum output tokens) in SQLite before network I/O. Concurrent local processes cannot reserve the same remaining budget twice.
- Actual API token usage replaces the reservation after a response. If a timeout or ambiguous network failure occurs, the reservation remains held rather than risking an untracked charge; inspect the local ledger before manually reconciling it.
- The provider itself checks `OPENAI_ALLOW_PAID_USAGE=true` before every network request, so direct Python use cannot bypass the paid-usage opt-in.
- Requests for models without a configured, verified standard price are blocked.
- The output limit defaults to 12,000 tokens per request.
- This local guard is an application-side safety layer, not an exact invoice or a substitute for setting a hard monthly spend limit in the OpenAI Platform. Atomic reservations protect concurrent local requests; ambiguous requests stay reserved until reconciled.

The model's current standard short-context rates are maintained in `modules/director/usage_budget.py`. Verify current pricing before changing them: https://developers.openai.com/api/docs/pricing

## Optional OpenAI still-image generation (paid API; disabled by default)

The Director can now pass its visual-production brief to the OpenAI Images API. This is a separate provider from the text-based creative Director and is never activated implicitly.

- Default image model: `gpt-image-2.6-flare`; override with `--image-model` or `OPENAI_IMAGE_MODEL`.
- Portrait source output: 1024×1536 PNG. The video renderer must crop/pad to final 1080×1920 (9:16); the source is not itself an exact 9:16 frame.
- Existing reference PNG/JPEG files are passed to the image-edit endpoint to help preserve character identity.
- When the Director creates a new character, the first generated character visual is also saved to the character's reusable master-reference path (with project-root path validation and no overwrite of an existing master).
- Each asset is one API request; the adapter does not retry or silently switch providers.
- Safety cap: at most 3 image requests per Python process by default. Set `OPENAI_IMAGE_MAX_REQUESTS_PER_RUN` to a different positive number only after checking the budget; this is a request-count guard, not a dollar cap.
- Image calls require the separate `OPENAI_IMAGE_ALLOW_PAID_USAGE=true` opt-in inside the provider, plus `OPENAI_API_KEY`.
- No image API request is made during tests or normal offline planning.

Example (only after you explicitly approve image-generation spend):

```powershell
$env:OPENAI_API_KEY = "YOUR_API_KEY"
$env:OPENAI_IMAGE_ALLOW_PAID_USAGE = "true"
python -m modules.production_manager.director_cli --provider offline --image-provider openai --character aathirai
```

Image generation is billed separately from text generation. Current OpenAI pricing lists image input at $8 and image output at $30 per million image tokens for standard processing, plus text input; actual cost depends on image-token usage and settings. Check the live pricing calculator before enabling it: https://platform.openai.com/pricing. The local text-token ledger does not account for image tokens, so do not treat the existing $5 text budget as an image-generation cap. Set a hard spend limit in the API platform before enabling paid image generation.

## Prepare the first pilot

Use Aathirai as the canonical lead. The Director autonomously creates the supporting cast and their character bibles. New characters do not require manual approval.

The command prints:
- the episode title and scene count;
- the production artifact path under `output/production`;
- the Google Flow package path under `output/flow`;
- machine-stage results and any blockers.

The production runner uses the authenticated `default` Flow profile and submits the shot prompts sequentially. Each generation is protected by a quote cap; the default episode-wide worst-case reservation is 30 credits (3 per shot), leaving a reserve in the current 50-credit account. It verifies every MP4 before marking the animation job complete. An ambiguous failure is stopped rather than retried, preventing accidental duplicate charges.

The existing Aathirai reference image is reused when present; supporting characters use their generated reference image when available, otherwise the matching scene key art.

## Generate the motion clips automatically

Resume from the saved production artifact. The runner builds the character-locked prompts, submits each shot to Google Flow, waits for completion, and stores the MP4s under `output/flow/clips/<episode_id>`.

```powershell
python -m modules.production_manager.resume_animation "output/production/<artifact>.json" --flow-profile default --max-credits-per-clip 3 --max-total-credits 30
```

The default episode cap is 30 credits, with a maximum of 3 credits quoted per clip. The cap is deliberately conservative; unused reserved capacity is not automatically spent on retries. Existing clips are reused when resuming. A failed or uncertain generation is not resubmitted automatically because Flow may already have charged it.

## Finish the pilot

Run the finalizer with the exact artifact and package paths printed by the prepare command:

```powershell
python -m modules.production_manager.complete_episode --artifact "output/production/<artifact>.json" --package "output/flow/<package>.json" --inbox "output/flow/clips/<episode_id>" --rights-file config/source-rights.json
```

On the first run, it creates a source-rights template and stops before rendering. Review the current terms for each source provider once and complete the template with evidence-supported details. This is a one-time source-policy setup, not a per-episode creative approval. Never claim commercial rights without checking the applicable terms.

After the policy is complete and all clips are present, rerun the same command. It generates narration/subtitles, renders five Shorts and a weekend compilation, runs technical QC, and creates a final-review report. If a required clip is missing, it reports the exact missing shot IDs.

## Human checkpoint

Only review the completed MP4s. No manual script, dialogue, character, shot, or intermediate production approval is requested. Publishing is not performed by the finalizer.

## Tests

```powershell
python -m pytest -q
```

The test suite covers offline planning, provider contracts and production workflows. A green test suite does not prove that OpenAI API access/credits, Edge TTS network access, Google Flow account access/credits, the unofficial gflow-cli client, or a real-world monetized-use license is available; those are environment/provider checks.

## Optional local AI vision inspection

A semantic visual reviewer is available through Ollama for machines with a locally installed multimodal vision model (for example, a compatible LLaVA model). It can compare a rendered frame with a supplied character reference and return explicit identity, style, and single-braid judgments. It is opt-in and makes no hosted API calls.

Install/start Ollama separately, pull a vision-capable model supported by your Ollama version, then call `OllamaVisionInspector` from Python. The default model name is `llava:7b`; override it with `OLLAMA_VISION_MODEL` and the local server with `OLLAMA_BASE_URL`. The model must support image inputs to Ollama's `/api/chat` endpoint.

```python
from modules.director.ollama_vision_inspector import OllamaVisionInspector

reviewer = OllamaVisionInspector()
report = reviewer.inspect_directory(
    "input/flow",
    expected_identity=(
        "Aathirai: preserve the benchmark face and proportions; "
        "exactly one single long black braid, never twin braids."
    ),
    reference_image="assets/characters/aathirai/reference-sheet.jpg",
)
print(report.to_dict())
```

This stage is optional because local vision models require additional disk/RAM/VRAM and model downloads. It is not enabled automatically, does not generate video, and does not replace final creator review. Uncertain or failed checks are flagged rather than treated as passes. The existing deterministic QC remains available without Ollama.
