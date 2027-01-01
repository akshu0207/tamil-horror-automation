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

For AI-generated story and screenplay content, run a local Ollama server and install the configured model:

```powershell
ollama pull qwen2.5:3b
```

The offline provider is useful for smoke tests, but it is a deterministic development provider and should not be treated as the final creative director.

## Prepare the first pilot

Use Aathirai as the canonical lead. The Director autonomously creates the supporting cast and their character bibles.

```powershell
$env:OPENAI_API_KEY = "YOUR_API_KEY"\n$env:OPENAI_ALLOW_PAID_USAGE = "true"\n$env:OPENAI_MODEL = "gpt-6.3-astra"\npython -m modules.production_manager.director_cli --provider openai --character aathirai
```

The command prints:
- the episode title and scene count;
- the production artifact path under `output/production`;
- the Kling package path under `output/kling`;
- machine-stage results and any blockers.

The existing Aathirai reference image is reused when present. New characters receive generated character bibles and reusable reference-generation briefs; they do not require manual character approval.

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

The test suite covers offline planning, provider contracts and production workflows. A green test suite does not prove that OpenAI API access/credits, a local Ollama model, Edge TTS network access, Kling website generation, or a real-world monetized-use license is available; those are environment/provider checks.
