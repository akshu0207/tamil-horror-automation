# Autonomous AI Director — local creative-provider milestone

## Product direction

The Director is the creative decision-maker for a Tamil-first, multi-genre
storytelling and filmmaking system. It selects a genre, proposes episodes, creates
character blueprints, remembers prior work, and will eventually direct production.

## Implemented in this branch

- `models.py`: typed episode pitches and reusable character blueprints.
- `memory.py`: local SQLite persistence for episode history and character identity.
- `core.py`: least-recently-used genre selection and provider orchestration.
- `continuity.py`: local fictional-world bible, canonical character identities,
  relationships, append-only episode events, and compact continuity context.
- `ollama_provider.py`: optional local Ollama chat adapter using structured JSON responses.
- `cli.py`: explicit offline or local-model mode selection.
- Tests cover orchestration, persistence, provider response parsing, originality,
  screenplay structure, rights metadata, and fictional-world continuity.

## Fictional-world continuity and canon

`ContinuityStore` uses the same SQLite database path as `DirectorMemory`; it
adds tables with `CREATE TABLE IF NOT EXISTS` and does not rewrite existing
episode or character records. It has no additional Python dependencies and works
without Ollama or a hosted model.

- A `WorldProfile` stores the world's premise, tone, and explicit rules.
- A `CanonicalCharacter` stores stable identity: appearance, personality,
  voice identity, role, and backstory. Registration is insert-once; silently
  replacing identity under the same character ID is rejected.
- A `Relationship` records typed links between two characters in the same world.
- A `ContinuityEvent` is append-only and linked to an episode ID. It may be
  recorded as a proposal (`canonical=False`) or accepted history
  (`canonical=True`).
- `build_context(world_id)` produces a deterministic world-bible prompt context
  containing established rules, identities, relationships, and canonical events.
  Non-canonical proposals are deliberately excluded.

Example:

```python
from modules.director.continuity import ContinuityStore

continuity = ContinuityStore("data/director_memory.sqlite3")
context = continuity.build_context("your-world-id")
print(context)
```

A future episode should be proposed against this context, then its continuity
changes should be reviewed and recorded as canonical events only after the
episode is accepted. State changes such as injuries, locations, possessions,
secrets, and relationship changes belong in event history rather than silently
overwriting character identity. This milestone provides the storage and context
foundation; it does not yet automatically infer or approve state transitions.

## Running the creative provider

The offline provider is a deterministic smoke-test catalogue, not AI. To use
open-ended local generation, install Ollama separately, download a model, and run:

```powershell
ollama pull qwen2.5:3b
python -m modules.director --provider ollama
```

The adapter talks only to the configured local Ollama endpoint. It adds no Python
package, cloud account, API key, or per-call charge. Model download size and local
RAM/CPU usage still apply. The offline mode is the default and never starts a
model or downloads anything.

## Planned production flow

1. Genre policy chooses a genre using creative history and configured constraints.
2. Creative provider proposes an episode concept and character blueprints.
3. Continuity and originality checks evaluate the proposal against persistent memory.
4. A screenplay agent expands the pitch and continuity context into scenes and dialogue.
5. A scene director creates performance instructions, shot plans, and emotion timelines.
6. Production adapters generate voices, character animation, sound, and the final edit.
7. Quality gates inspect the output before a publishing adapter can upload it.
8. Analytics feed audience signals back into future creative planning.

## Current limitations

The local Ollama adapter generates episode concepts and character blueprints only.
The continuity store is provider-independent but is not yet automatically wired
into every generation request or screenplay. It stores explicit canon supplied by
the application; it does not independently decide whether an episode is true
within a fictional universe. It does not produce images/video, animate characters,
synchronise lips, or publish videos. Model output can be inconsistent or inaccurate;
schema validation and internal similarity checks are safeguards, not proof of
originality or cultural quality. Human review remains important before publication.

## Cost and safety boundaries

- Local SQLite and local model inference; no cloud database.
- No paid API is called by default.
- No silent paid calls, downloads, or automatic publishing.
- Publishing and external generation remain separate adapters and require explicit
  configuration and safeguards.
- Audience analytics should inform creative decisions, not cause imitation of
  copyrighted characters or repetitive content.

## Originality and copyright guardrails

Original creation is a product requirement, not an optional writing preference.

- Generation prompts explicitly prohibit copying, tracing, paraphrasing, reskinning,
  rebooting, continuing, crossing over, or closely echoing existing works and
  recognisable characters, settings, dialogue, scenes, costumes, catchphrases,
  plot sequences, twists, and distinctive visual identities.
- The Director may use broad genre conventions (for example, suspense or a
  coming-of-age arc), but must invent the specific expression: world rules,
  characters, relationships, motivations, dialogue, scenes, and outcomes.
- `originality.py` compares new pitch text against the project's own stored
  episode archive and blocks strong textual collisions.
- These checks are deliberately conservative but limited. They do not search
  every film, book, game, song, image, script, or unpublished work in existence,
  and text similarity cannot detect every derivative idea or visual resemblance.
- Therefore, no AI system can honestly guarantee that an output is globally
  unique or legally cleared. Model training sources and outputs cannot be fully
  audited by this project. A clean internal audit is not legal clearance.
- Before publication, run a broader human review and, as the project grows,
  add licensed reference catalogues and separate checks for dialogue, visual
  designs, music, sound, and generated assets. Reject uncertain close matches;
  never publish a known imitation.

The target is original work by design, with layered checks and a human review
gate—not a false promise of zero possible similarity.


## Asset production management

The production blueprint declares required environment visuals, reusable character
visuals, individual dialogue voice assets, and scene sound-effect assets. The
local `AssetProductionManager` stores supplied files and their declared rights
metadata in a separate SQLite database (`data/director_assets.sqlite3`).

Example:

```python
from modules.director.asset_manager import AssetProductionManager

assets = AssetProductionManager()
assets.register(
    "scene-001-environment",
    "environment_visual",
    "assets/visuals/scene_001.png",
    {
        "path": "assets/visuals/scene_001.png",
        "rights_basis": "original",
        "creator": "Your name or team",
        "media_type": "image",
        "creation_method": "Describe how this original asset was created",
    },
)
report = assets.audit(blueprint, base=".")
print(report)
```

The audit blocks readiness when required files are missing, rejected, or have
invalid declared rights metadata. A type-based reuse lookup is only a candidate
list: it does not establish that an image depicts the correct character or
matches a world's canonical appearance. Rights metadata is a declaration and
must be checked against actual licence/creation evidence by a responsible person.
The manager does not generate visuals, synthesize voices, animate characters,
perform lip-sync, or publish videos.


## Autonomous production orchestration

`AutonomousProductionOrchestrator` coordinates the existing modules in order:

1. Generate and persist an episode concept.
2. Generate and validate its screenplay.
3. Run narrative review; stop if blocker findings are returned.
4. Generate and validate the scene-direction plan.
5. Build the production blueprint.
6. Audit required assets when an `AssetProductionManager` is configured.

The result contains each available artefact, an ordered stage report, any failure
message, and one of these terminal statuses:

- `failed` — a stage raised an error; later stages do not run.
- `blocked_by_narrative_review` — the review reported a blocker.
- `awaiting_asset_audit` — no asset manager was configured.
- `awaiting_assets` — required assets are still missing, rejected, or invalid.
- `ready_for_production` — all blueprint-required assets passed the local audit.

Warnings from the current heuristic narrative reviewer do not block the run.
A ready status means only that the local asset audit passed; it is not proof of
copyright clearance, creative quality, animation readiness, or publishability.

Example:

```python
from modules.director.asset_manager import AssetProductionManager
from modules.director.core import DirectorCore, OfflineConceptProvider
from modules.director.memory import DirectorMemory
from modules.director.orchestrator import AutonomousProductionOrchestrator
from modules.director.screenplay_engine import OfflineScreenplayProvider, ScreenplayEngine

director = DirectorCore(DirectorMemory(), OfflineConceptProvider())
orchestrator = AutonomousProductionOrchestrator(
    director,
    ScreenplayEngine(OfflineScreenplayProvider()),
    asset_manager=AssetProductionManager(),
)
result = orchestrator.run()
print(result.status)
print(result.to_dict())
```

This orchestrator connects planning and readiness checks only. It does not
generate media, synthesize voice, animate, lip-sync, render, or publish.


## Local visual asset production — first implementation

`VisualAssetEngine` consumes a validated episode pitch and production blueprint.
It creates SVG files for the blueprint's required `environment_visual` and
`character_visual` assets, using the dependency-free
`ProceduralSVGProvider`. Outputs are written under
`output/assets/visuals/` by default and can be registered directly with the
local `AssetProductionManager`.

The provider uses only locally generated vector primitives and descriptions
supplied by the current fictional production. It does not fetch stock imagery,
call a hosted image model, load a large local model, or intentionally reference
existing franchises or artists. Character portraits are stylised concept-art
placeholders and environment images are stylised 16:9 backdrops. This is the
first affordable visual-production slice, not a finished animation system.

Example:

```python
from modules.director.asset_manager import AssetProductionManager
from modules.director.visual_asset_engine import VisualAssetEngine

manager = AssetProductionManager()
visuals = VisualAssetEngine(asset_manager=manager)
report = visuals.produce(episode, blueprint)
print(report.generated, report.failed)
print(manager.audit(blueprint))
```

Only visual asset requirements are generated. Dialogue voice and sound-effect
requirements remain missing until their own production stages create and register
real files. The generated SVGs are marked as original procedural assets with
provenance metadata, but metadata is a declaration rather than independent legal
verification. Procedural generation cannot guarantee global uniqueness. The
artwork is not yet animated, lip-synced, or automatically rendered into a final
film. A later milestone must add richer visual generation and a motion/animation
backend while preserving the same provenance gate.


## Orchestrator integration for local visual production

The orchestrator accepts an optional `VisualAssetEngine`. When supplied, it runs
visual production immediately after the blueprint is created and before the final
asset audit. The resulting report is included in `ProductionRun` and its
serialised dictionary. The asset manager then audits the generated visuals along
with all other blueprint requirements. Missing dialogue voice and sound assets
remain visible and keep the run in `awaiting_assets`.

Example:

```python
from modules.director.asset_manager import AssetProductionManager
from modules.director.visual_asset_engine import VisualAssetEngine

assets = AssetProductionManager()
visuals = VisualAssetEngine(asset_manager=assets)
orchestrator = AutonomousProductionOrchestrator(
    director,
    screenplay_engine,
    asset_manager=assets,
    visual_engine=visuals,
    visual_output_directory="output/assets/visuals",
)
run = orchestrator.run()
print(run.status)
print(run.to_dict()["visual_report"])
```

Visual production is opt-in at orchestrator construction so existing planning
workflows do not unexpectedly write files. The SVG provider generates concept
art only; it does not animate or render a film. A partial visual failure is
reported in the visual stage and the subsequent audit continues to identify
missing required files.


## Lightweight character animation prototype

`CharacterAnimationEngine` produces self-animating SVG assets locally, without
Pillow, a neural video model, cloud services, or additional Python dependencies.
The provider supports a small, explicit set of expression presets (curious, happy,
afraid, sad, neutral) and motion presets (idle, wave, surprised). SVG SMIL
animations describe looping body bob/breathing and arm movement. Assets can be
registered in the existing SQLite asset registry with declared original-creation
provenance.

Example:

```python
from modules.director.animation_engine import CharacterAnimationEngine
from modules.director.asset_manager import AssetProductionManager

assets = AssetProductionManager()
animation = CharacterAnimationEngine(asset_manager=assets)
result = animation.create(
    asset_key="minni-wave",
    character_name="மின்னி",
    visual_identity="Indigo shawl, copper pendant, silver braid.",
    expression="happy",
    motion="wave",
)
print(result.path)
```

This prototype is a browser-previewable animated SVG, not an MP4 or a full
animation system. SVG SMIL support varies between viewers. It does not yet
perform skeletal rigging, walking cycles, scene-aware acting, phoneme-driven
lip-sync, or frame rendering. The next integration step is to rasterise timed
SVG frames through a lightweight renderer and connect those frames to FFmpeg,
while preserving character identity and the asset rights gate. No claim is made
that procedural designs are globally unique or legally cleared.


### Static frame-sequence export

The animation engine also exposes `create_frames(...)`, which samples the
procedural motion cycle into numbered static SVG files. The frame count and FPS
are bounded to avoid accidentally producing huge local output. Each frame has
the same canvas and character identity, with per-frame transforms baked into
the SVG rather than relying on browser playback.

```python
sequence = animation.create_frames(
    asset_key="minni-wave",
    character_name="மின்னி",
    visual_identity="Indigo shawl, copper pendant, silver braid.",
    frame_count=24,
    fps=12,
    expression="happy",
    motion="wave",
)
print(sequence.frame_paths, sequence.duration_seconds)
```

These files are vector frames, not raster PNGs. A separate rasterisation adapter
is still required before FFmpeg can assemble them into a broadly compatible MP4.
This separation avoids silently depending on an uninstalled browser or native
SVG renderer on the developer's machine.


### Rasterisation and character MP4 clips

`AnimationVideoRenderer` converts each static SVG frame into a PNG through a
small adapter contract, then invokes FFmpeg to assemble the numbered PNGs into
a silent H.264 MP4. CairoSVG is the optional default adapter and is imported
only when rendering is requested; it is deliberately excluded from the core
requirements so the normal test/development environment does not gain extra
native dependencies.

Install the optional dependency only when ready to render:

```powershell
python -m pip install -r requirements-animation.txt
```

Example:

```python
from modules.director.animation_engine import CharacterAnimationEngine
from modules.video_engine.animation_video import AnimationVideoRenderer

engine = CharacterAnimationEngine()
sequence = engine.create_frames(
    asset_key="minni-wave",
    character_name="மின்னி",
    visual_identity="Indigo shawl, copper pendant, silver braid.",
    frame_count=24,
    fps=12,
    expression="happy",
    motion="wave",
)
clip = AnimationVideoRenderer().render(sequence, "output/videos/minni-wave.mp4")
print(clip)
```

The resulting clip is a silent character layer, not a finished episode. Audio,
scene compositing, dialogue timing, phoneme-based lip-sync, and full-body
skeletal animation remain separate future work. CairoSVG may require native
Cairo libraries on some Windows setups; if installation fails, the renderer
contract permits a different locally installed SVG rasteriser without changing
the animation engine. Rendering checks frame existence and non-empty outputs,
but visual review remains necessary.


### Character compositing over environments

Character frame export accepts `transparent_background=True`, allowing the
procedural character to be rasterised with an alpha channel rather than a
painted backdrop. `CharacterSceneCompositor.render_over_background()` then
uses FFmpeg's overlay filter to place that frame sequence over a supplied
environment image. The scene canvas and character size/position are configurable;
the output is a silent MP4 whose duration follows the character sequence.

Example:

```python
from modules.director.animation_engine import CharacterAnimationEngine
from modules.video_engine.animation_video import CharacterSceneCompositor

sequence = CharacterAnimationEngine().create_frames(
    asset_key="minni-in-the-garden",
    character_name="மின்னி",
    visual_identity="Indigo shawl, copper pendant, silver braid.",
    frame_count=48,
    fps=12,
    expression="afraid",
    motion="surprised",
    transparent_background=True,
)
scene_clip = CharacterSceneCompositor().render_over_background(
    sequence,
    "output/assets/garden_environment.png",
    "output/videos/minni_garden_scene.mp4",
    x=300,
    y=900,
)
print(scene_clip)
```

This is a first compositing primitive: one procedural character over one still
background. It does not yet infer blocking from screenplay text, animate the
camera/background, coordinate multiple characters, or synchronise dialogue and
lip movement. The transparent frame option must be enabled when exporting the
sequence; otherwise its character backdrop will cover the environment. Inspect
the rendered scene and alpha edges before publication.
