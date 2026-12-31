# Autonomous AI Director — multi-genre storytelling and film production

This repository is evolving from a Tamil horror-short toolkit into a **cost-conscious,
multi-genre AI filmmaking system**. The long-term goal is an autonomous Director that
can invent episode concepts, create original characters, remember fictional worlds,
write screenplays, direct scenes, coordinate production, and learn from audience
feedback.

The project is being developed incrementally. Existing Tamil story, voice, audio,
and FFmpeg rendering tools are retained while the Director's creative orchestration
and memory are built around them.

## Current capabilities

- Validate reviewed Tamil story JSON and compare concepts against archived stories.
- Generate fallback Tamil narration with Microsoft Edge TTS (`ta-IN-PallaviNeural`).
- Mix narration, ambience, and timed sound effects with FFmpeg.
- Render a 9:16 MP4 from supplied scene images and a finished audio track.
- Store Director episode concepts and reusable character blueprints in local SQLite.
- Select the least recently used genre from horror, mystery, comedy, fantasy,
  science fiction, drama, romance, and adventure.
- Generate episode pitches through a replaceable creative-provider interface.
- Apply originality-first generation rules and compare new pitches against the project's internal story archive.
- Block audio mixing unless narration, background music, and every sound-effect stem have complete rights/provenance records.
- Block final video rendering unless every scene image and the final audio master has a complete rights/provenance record.
- Expand pitches into structured screenplays with scene action, emotional beats, camera directions, sound cues, and dialogue.
- Package screenplays into Creative Studio briefs with scene cards, dialogue-review checklists, canonical character guardrails, and an episode-to-episode suspense planning sheet; human review remains required.
- Keep deterministic offline providers for development and automated tests; these are scaffolds, not AI-quality creative generation.
- Store fictional worlds, stable character identities, relationships, and explicitly approved continuity events in local SQLite; non-canonical proposals are excluded from story context.
- Store provider-independent, versioned character bibles in `config/characters/` and load them through a validated profile contract; Aathirai (ஆதிரை), nicknamed Kichu (கிச்சு), is the first canonical recurring character. Her visual reference image, voice reference, and final animation provider remain explicitly pending.
- Pass approved world canon into screenplay-provider requests so hosted screenplay generation can preserve established identities, relationships, world rules, and events.
- Validate screenplay metadata, scene numbering, dialogue speakers, and registered character identity before returning a screenplay; reject invalid output.
- Run a separate offline narrative-review pass that reports evidence-backed craft warnings and suggested improvements without silently editing screenplays or canon.
- Translate approved screenplays into structured scene-direction plans with shot lists, camera movement, character blocking, performance cues, lighting, atmosphere, sound design, and transitions; validate scene traceability and declared performers.
- Convert screenplays and direction plans into render-independent production blueprints with shot timing, dialogue sequence cues, environment/character visual requirements, per-line voice assets, sound-effect assets, and explicit pending rights status.
- Track supplied production assets in a local SQLite registry, reuse compatible registered assets by type, and audit blueprint readiness for missing files, rejected assets, and incomplete rights metadata.
- Generate original, lightweight 2D SVG environment and character concept assets locally from the episode and character descriptions, then register their declared provenance automatically.
- Create lightweight animated SVG character assets with procedural idle breathing/bobbing, waving, and selectable facial expressions, with optional provenance registration.
- Export deterministic, numbered static SVG frame sequences from those motion presets.
- Retain the SVG/Pillow character renderer only as a deprecated prototype; it is not the production animation path.
- Use an asset-first cinematic 3D anime character workflow: authored meshes, designed hair and clothing, reusable skeletal rigs, facial controls, and animation actions. Final characters must not be assembled from primitive placeholder shapes.
- Validate character design briefs and authored Blender asset manifests, including required mesh roles, rig controls, animation actions, resource budgets, provenance fields, and Blender project existence.
- Provide a Blender-first, headless 3D render backend with conservative thread limits, PNG-sequence output, timeouts, and frame validation. Blender remains an optional external application.
- Coordinate concept, screenplay, narrative review, scene direction, blueprint creation, optional local visual asset production, and final asset-readiness auditing through one fail-closed production orchestrator.
- Export approved, asset-audited production blueprints into persistent manual Kling animation jobs; the orchestrator maps every planned shot into a character-consistent prompt package and never spends credits or calls a remote API.
- Build deterministic media handoff plans from production blueprints, mapping visual assets, per-line Tamil voice tasks, and original sound-design tasks.
- Generate SRT subtitles only from explicitly reviewed timings; never invent dialogue timing from text length.
- Run ffprobe-based export QC for portrait dimensions, audio/video streams, duration and file integrity.
- Run automated tests with pytest.

## Run the Director

Offline smoke test (no model required):

```powershell
python -m modules.director
```

An optional Ollama adapter exists for machines with sufficient disk space, but
Ollama is not required and no model is downloaded by default. An optional
OpenAI-compatible adapter is also available for a hosted endpoint you choose. It
is disabled unless explicitly configured; no provider, API key, or paid service is
bundled or selected for you.

To use a compatible endpoint, set these variables in PowerShell (replace the
example values with details from a provider whose pricing and limits you checked):

```powershell
$env:DIRECTOR_API_BASE_URL = "https://your-provider.example/v1"
$env:DIRECTOR_API_KEY = "your-api-key"
$env:DIRECTOR_MODEL = "your-model-name"
python -m modules.director --provider api
```

Never commit the API key. A hosted endpoint may have limits or charges; no
provider is represented as permanently free. The API adapter supports pitch and
screenplay generation, while the CLI currently generates a pitch.

## Director foundation

The Director implementation lives in `modules/director/`:

- `models.py` — typed episode pitches and character blueprints.
- `memory.py` — local SQLite persistence for episode history and character identity.
- `core.py` — genre selection, provider contract, and orchestration.
- `ollama_provider.py` — optional local Ollama adapter; not required for development.
- `api_provider.py` — optional configurable OpenAI-compatible adapter for pitches and screenplays; no provider is hardcoded.
- `originality.py` — internal archive similarity gate; not global copyright clearance.
- `rights_gate.py` — fail-closed provenance metadata validation for production media.
- `screenplay.py` and `screenplay_engine.py` — typed screenplay artefacts and provider-driven expansion.
- `screenplay_validator.py` — deterministic structural and registered-character validation gate.
- `creative_studio.py` — scene cards, dialogue review, character continuity reference, and serial suspense planning.
- `narrative_review.py` — provider-independent narrative review contract and free offline heuristic reviewer.
- `scene_direction.py` and `direction_engine.py` — typed shot plans, performance cues, and validated scene-by-scene directing plans.
- `production_blueprint.py` and `production_blueprint_engine.py` — render-independent production plans and required visual, voice, and sound asset tracking.
- `asset_manager.py` — local SQLite asset registry, file checks, reuse lookup, rejection tracking, and blueprint readiness audit.
- `modules/production_manager/media_pipeline.py` — blueprint-to-media handoff, timed SRT generation, and ffprobe technical QC.
- `visual_asset_engine.py` and `visual_engine/svg_provider.py` — dependency-free procedural SVG concept-art generation for environments and character portraits, with automatic local asset registration.
- `animation_engine.py` — creates animated SVG character assets and deterministic static frame sequences.
- `video_engine/blender_backend.py` — optional Blender background-render adapter for bounded PNG frame sequences; Blender is installed separately and is not a Python dependency.
- `video_engine/animation_video.py` — legacy SVG/Pillow animation prototype, retained temporarily for comparison and regression tests.
- `orchestrator.py` — end-to-end planning, optional visual-production coordination, stage reports, explicit production stop/wait statuses, and human-approved animation-job export after asset readiness.
- `cli.py` — Director command-line entry point.
- `tests/` — automated tests for Director, provider adapters, and screenplay structure.

The optional local and hosted adapters can generate episode concepts and character
blueprints. The hosted adapter can also expand a pitch into a structured screenplay.
The default screenplay layer remains a deterministic offline scaffold. Persistent fictional-world continuity and canon storage are implemented as a provider-independent SQLite foundation and can now be injected into screenplay generation. The hosted screenplay adapter receives this context and is prompted to preserve it; the offline scaffold accepts the context contract but does not perform creative canon reasoning. Every generated screenplay now passes a deterministic validation gate for metadata, scene numbering, declared dialogue speakers, and registered character identity. A separate offline narrative-review layer flags measurable craft warning signs and provides evidence and suggestions; its heuristic score is not a quality guarantee, and it cannot reliably judge deep plot meaning or prove global originality. The offline scene-direction provider is a production-planning scaffold, not semantic AI direction. The production blueprint layer maps those plans to required media assets and keeps rights status pending until evidence is reviewed. The orchestrator coordinates all planning stages, stops on generation/validation failures or narrative blockers, and waits for required assets rather than pretending production is ready. The local asset manager registers supplied files, validates declared rights metadata, and reports readiness; it does not generate media or independently verify licences/ownership. Asset reuse is only a type-based candidate lookup and still needs character/world/context review. The first visual provider creates stylised 2D SVG concept art only. A separate animation engine now creates basic browser-previewable SVG motion and expression assets, but these are not yet rasterised into video frames or integrated into the Director orchestrator. Static SVG frame sequences from the project's procedural character provider can be rasterised to transparent PNG with the optional Pillow dependency and assembled into silent character MP4 clips. The Pillow adapter supports this project's generated character SVG format; it is not a general-purpose SVG renderer. This is not photorealistic generation, sophisticated full-body acting, or lip-sync. Voice generation, frame-based character animation, lip-sync, and automatic YouTube publishing are not yet integrated into the Director orchestrator. A generated concept is a
creative draft, not verified global originality or legal clearance. Prompts prohibit
imitation and an internal text-similarity gate catches close collisions with archived
project stories; neither can prove that an idea has never appeared anywhere in the
world. Human review remains required.

See [the Director architecture document](docs/director-architecture.md) for the
creative workflow and [the 3D video-engine architecture](docs/3d-video-engine-architecture.md)
for the Blender-first production redesign. See the [media rights and
provenance guide](docs/media-rights-provenance.md) for the required manifest records.

## Cost and privacy principles

- Local-first development and SQLite storage.
- No cloud database or paid API is called by default; hosted API use is opt-in and may cost money.
- External model and media-generation providers must be explicitly configured.
- No silent paid calls or automatic publishing.
- Keep generated videos and local databases out of Git; preserve source code,
  configuration examples, tests, and appropriately licensed assets.

## Requirements

- Python 3.11 or newer
- FFmpeg (including `ffprobe`) installed and available on `PATH`
- Python packages in `requirements.txt`

Install Python dependencies:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
```

Check the local environment:

```powershell
python main.py
ffmpeg -version
ffprobe -version
```

## Audio mixing

The audio mixer reads `config/audio_presets.json`:

```powershell
python modules/audio_engine/audio_mixer.py --profile config/audio_presets.json
```

Update the profile's narration, music, cue timestamps, output path, and an
`assets` provenance record for every input stem (narration, optional music, and
each sound effect) before mixing. The mixer now stops before FFmpeg if any input
has missing, invalid, or duplicate rights metadata. See the [media rights and
provenance guide](docs/media-rights-provenance.md) for the required fields.
Metadata validation does not independently verify licences or ownership; review
the actual terms and evidence for your intended YouTube use.

## Vertical video rendering

Create a scene manifest using `config/video_scenes.example.json` as a template.
Each scene needs an image path and a positive duration. Paths in the manifest are
resolved relative to the manifest file. Provide a finished audio master and
(optionally) an SRT subtitle file:

```powershell
python -m modules.video_engine.video_renderer `
  --manifest config/my_story_scenes.json `
  --audio output/audio_previews/my_story_mix.mp3 `
  --subtitles output/subtitles/my_story.en.srt `
  --output output/videos/my_story.mp4
```

The renderer scales and center-crops images to 1080x1920 by default, concatenates
the scenes, adds optional subtitles, and muxes the audio into an H.264/AAC MP4.
AI visual generation and character animation are separate stages and are not yet
automated here.

## Story format

Reviewed story files should be UTF-8 JSON and include `title`, `hook`,
`narration`, `ending`, `concept`, and a non-empty `visual_beats` list.
Character/segment narration JSON uses `characters` and `segments`; each segment
identifies a `speaker`, `text`, and optional `emotion`.

## Tests

```powershell
python -m pytest -q tests
```

## Production notes

- The current voice generator uses online Edge TTS. It is not Geetha TTS.
- The Geetha WAV files in `assets/audio/` are sample outputs, not an integrated
  inference backend.
- The originality checker is a text-similarity heuristic, not proof of legal or
  creative uniqueness.
- The legacy still-image renderer remains available. The Blender backend is an early rendering adapter only; it does not yet create rigged characters, believable acting, or lip-synced scenes.
- Review generated stories, voices, visuals, audio, and asset licences before
  publishing. Automated publishing will be added only behind explicit safeguards.


## Recurring character visual consistency

Canonical character bibles live in `config/characters/`. The provider-independent
consistency engine turns a validated profile into a reusable reference specification,
builds shot prompts with immutable visual identity anchors, and audits authored prompts
for missing anchors. Intentional wardrobe variations must include a reason and episode
ID so they cannot silently leak into another episode.

Example:

```python
from modules.director.character_profiles import load_character_profile
from modules.director.character_consistency import CharacterConsistencyEngine

profile = load_character_profile("aathirai")
engine = CharacterConsistencyEngine()
reference = engine.build_reference_spec(profile)
shot_prompt = engine.build_shot_prompt(
    profile,
    "Kichu turns toward a strange sound in a moonlit Tamil village street.",
    episode_id="episode-001",
)
audit = engine.audit_shot_prompt(
    profile, shot_prompt, episode_id="episode-001"
)
assert audit.passed
```

This layer prepares and checks prompts; it does not generate or inspect images, and
prompt checks cannot guarantee that a third-party image/video model follows every
identity constraint. The selected conversational visual reference is still not stored
in the repository, so the profile's reference-image status remains descriptive only.


## Manual Kling shot-package export

The Director can export a provider-neutral character reference brief and shot prompts
for manual use in Kling. This is a preparation/export step only: it does not connect
to Kling, submit generations, download outputs, or spend credits. Add the approved
original character reference image in Kling yourself; the repository currently records
that image as pending.

Copy the example shot list and edit the scene descriptions:

```powershell
Copy-Item config/kling_shots.example.json config/my_episode_shots.json
```

Export a 5-second-per-shot draft package:

```powershell
python -m modules.director.kling_package `
  --character aathirai `
  --episode-id pilot-001 `
  --scenes config/my_episode_shots.json `
  --duration 5 `
  --output output/kling/pilot-001.json
```

The JSON contains the character identity brief, a prompt and negative prompt for each
shot, and suggested vertical draft settings. Settings are suggestions, not a guarantee
of current Kling account options or credit costs. Check the live interface before
generating and review commercial-use terms before monetised publication.

### Animation provider interface

The provider-independent animation contract lives in `modules/video_engine/providers/`:

- `base.py` — shared animation request, job status, and provider protocol.
- `kling_manual.py` — adapts the existing Kling package exporter and persists each export as a local job.
- `registry.py` — explicit provider registration and selection.
- `jobs.py` — local SQLite job history, artifact-path tracking, timestamps, episode filtering, and guarded lifecycle transitions.

Every successful manual Kling package export creates a persistent `awaiting_manual_generation` job in `data/animation_jobs.sqlite3`. Job IDs are unique even when the same episode is exported repeatedly. A newly constructed provider can retrieve existing jobs after a process restart. The job store can also be injected into the provider for tests or a custom database location.

Example:

```python
from modules.video_engine.providers import AnimationRequest, KlingManualProvider

provider = KlingManualProvider()
job = provider.submit(request)  # request is an AnimationRequest
print(job.job_id, job.status, job.artifact_path)
print(provider.get_status(job.job_id))
```

The provider only writes the local JSON package and SQLite record. It does not authenticate, call Kling, spend credits, or download videos. Manual generation and importing/reviewing the finished video remain human-controlled. The default registry only enables this free-first manual adapter; paid/API providers are intentionally not enabled until pricing, credentials, and explicit spend controls are implemented and reviewed.


### Autonomous Director export to Kling

The Director creates the story, screenplay, cast, scene direction and shot
prompts. The orchestrator exports a persistent Kling manual-import package
without an intermediate human approval gate:

```powershell
python -m modules.production_manager.director_cli --provider ollama --character aathirai
```

Use `--provider api` for a configured OpenAI-compatible endpoint, or
`--provider offline` only for deterministic structural smoke tests. The offline
provider is not a production-quality story writer. The configured creative
provider must support both concept and screenplay generation.

The CLI writes a JSON shot package and a SQLite job record. The manual Kling
adapter does not authenticate, submit generations, spend credits, poll jobs or
download videos. Generate the prompts in Kling yourself and import the resulting
clips using the exact shot IDs. No credit balance or model cost is guessed.



## Local Production Desk

Start the lightweight local dashboard:

```powershell
python -m modules.production_manager.dashboard
```

Then open http://127.0.0.1:8765. It supports local weekly release planning,
manually recording a verified Kling credit balance, production counts and
YouTube sync status. It does not generate, spend credits or publish.

See [Dashboard and YouTube sync guide](docs/dashboard-and-youtube-sync.md)
for the optional read-only channel analytics setup. See
[SQLite Production Ledger](docs/sqlite-production-ledger.md) for persisted
production records and approval safeguards.


### Tamil screenplay voice and captions

After the Director CLI writes the episode artifact, generate a timed Tamil voice
track and matching SRT captions from the screenplay:

```powershell
python -m modules.voice_engine.screenplay_voice --screenplay .\output\production\YOUR_EPISODE_ID.json
```

The voice engine creates one audio master, line-level voice files, an SRT and a
voice manifest. It defaults to the Edge TTS Tamil female voice; a JSON voice map
can assign a configured Tamil voice ID to individual character names. Review
pronunciation, delivery and character differentiation in the final video.

### One-command episode completion after Kling

After you have generated and downloaded every Kling shot, place the files in
`input/kling/` using their exact shot IDs as filenames. Then run:

```powershell
python -m modules.production_manager.complete_episode --artifact .\output\production\YOUR_EPISODE_ID.json --package .\output\kling\YOUR_EPISODE_ID.json --rights-file .\config\rights\YOUR_EPISODE_ID.json
```

The finalizer imports clips, generates Tamil narration/dialogue and timed SRT
captions, creates five weekday Shorts plus one weekend compilation, renders
vertical MP4s, runs technical QC and requests final-video review. It reuses
existing valid voice manifests when rerun. It does not upload or schedule videos.

On the first run, if the reusable source-policy file is absent or incomplete, the finalizer
writes a template under `output/production/` with one entry per external source
(currently Kling manual downloads and Edge TTS), rather than one entry per file.
Review each provider's current terms once for monetized YouTube use, then record
the actual rights basis, creator, and licence/evidence in that source entry.
Reuse the same policy file for later episodes. The gate applies those reviewed
source policies to each derived asset and checks file coverage; it cannot
independently prove that a licence claim is true. Never mark a source reviewed
unless you have checked the provider terms and confirmed your intended use.

### Render the weekly videos

After the clips and Tamil voice tracks are ready, render all five weekday Shorts
and the weekend compilation from the same source footage. The finalizer expands the reusable, reviewed source policies into per-file
provenance records before rendering; it fails closed if a source policy is
missing, unreviewed, or lacks evidence.

```powershell
python -m modules.production_manager.weekly_renderer --video-plan .\output\releases\weekly-video-plan.json --clip-manifest .\output\production\clip-manifest.json --voice-manifest .\output\audio\YOUR_EPISODE_ID-voice-manifest.json --rights-file .\config\rights\YOUR_EPISODE_ID.json
```

The renderer produces five vertical MP4 Shorts, one weekend compilation and a
technical QC report. You review the completed videos; the tool does not publish.

### Kling manual clip handoff

The Director CLI now exports a shot package with stable shot IDs as part of the
planning run. Start it with your configured creative provider:

```powershell
python -m modules.production_manager.director_cli --provider ollama --character aathirai
```

Use the exact Kling package path printed by the CLI. Generate those shots in Kling,
save each download into `input/kling/` using the matching shot ID as the filename
(for example `scene-001-shot-001.mp4`), then import them:

```powershell
python -m modules.production_manager.clip_ingest --package .\output\kling\YOUR_EPISODE_ID.json
```

The importer copies exact matches into `output/assets/clips/` and writes
`output/production/clip-manifest.json`. It never guesses when a file is missing
or when multiple downloads match the same shot. Unmatched and ambiguous files are
reported for correction. It does not log into Kling or spend credits.

Imported clips can be assembled with `render_kling_clips` after a finished audio
master, optional SRT, and explicit rights/provenance records are present in the
clip manifest. The render path deliberately fails closed when rights metadata is
missing; a file import is not proof of commercial-use permission.

### Media production handoff

Create a local work package from a recorded production blueprint using `build_media_plan(blueprint.to_dict(), asset_paths, voice_by_character={...})`. It maps planned shots to visual assets, dialogue lines to separate voice-generation tasks, and sound cues to original/cleared asset tasks. Missing visual mappings block render readiness. The plan does not generate voice automatically or assert that a file path is rights-cleared.

Use `write_srt(cues, path)` with explicitly reviewed start/end timings to create Tamil-compatible UTF-8 SRT captions. It rejects invalid, overlapping, or unordered cues rather than guessing timing. After rendering with the existing FFmpeg renderer, `inspect_render(path)` uses ffprobe to check portrait dimensions, audio/video streams and duration. Technical QC is not creative or rights approval.


### Serialised weekly release manager

`modules/production_manager/release_manager.py` builds a six-piece editorial release package from the saved weekly calendar: five weekday Shorts with ordered story beats, then a weekend compilation assembled from the same source-footage group. It requires an explicit weekend cliffhanger and next-week teaser, validates the shared footage group and release ordering, and can link consecutive weekly packages for continuity review. The package is a local JSON plan only; it does not edit media, upload, schedule or publish. Human review remains required to confirm that the next week's opening pays off the prior cliffhanger.


### Local automation scheduler

The standard-library SQLite scheduler persists jobs and run history, claims due work under a short database transaction, runs registered handlers outside the lock, retries failures with capped exponential backoff, recovers expired worker leases, and writes JSONL audit logs. Only registered task names can execute. The built-in `director_plan` handler runs the local Director CLI (offline by default); it does not call Kling, spend credits, upload or publish.

Examples (PowerShell):

```powershell
# Add a recurring local planning run (every 24 hours)
python -m modules.production_manager.automation_cli add-director-plan --job-key daily-plan --interval-seconds 86400
# Inspect jobs and run anything due
python -m modules.production_manager.automation_cli list
python -m modules.production_manager.automation_cli run-due
# Optional foreground worker; Ctrl+C stops it
python -m modules.production_manager.automation_cli daemon --poll-seconds 30
```

The daemon is a foreground process, not a Windows service. For unattended execution, use Windows Task Scheduler to invoke `run-due` at the desired interval, or configure a supervised process yourself. Keep provider generation and YouTube publishing behind separate explicit approval workflows.


### YouTube publishing (explicit approval required)

Read-only channel sync remains separate from upload permissions. Upload uses a dedicated OAuth token with only the `youtube.upload` scope, stored locally at `data/youtube-upload-token.json`; do not commit OAuth client secrets or token files. Add an approval in the dashboard with action `youtube_upload` and the exact content key as target. After reviewing the final MP4 and metadata, run:

```powershell
python -m modules.production_manager.youtube_publish_cli --content-key aathirai-001-short-01 --video output\renders\short-01.mp4 --metadata output\youtube\short-01.json --publish-at 2027-01-05T12:00:00+05:30
```

The metadata JSON must contain reviewed `title`, `description`, an explicit boolean `made_for_kids` decision, and optional `tags`. Do not guess the audience declaration. Without `--publish-at`, the upload defaults to private. With a future timezone-aware `--publish-at`, YouTube receives a private scheduled upload. The CLI checks the matching `youtube_upload` approval before opening OAuth or uploading. YouTube API quota and Google OAuth consent/testing configuration apply. Uploads are irreversible external actions once accepted by YouTube; approve only the exact file and metadata you intend to send. This integration does not reply to comments, alter existing videos, or auto-publish from the scheduler.
