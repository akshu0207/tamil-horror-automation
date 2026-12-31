# 3D film-production engine — Blender-first design

## Decision

The production renderer is moving from procedural SVG/Pillow character frames to
a real 3D scene pipeline built around Blender. Blender is an optional external
application; the Python application remains responsible for creative planning,
continuity, validation, asset rights records, orchestration, and final assembly.

The first target is **cinematic stylised 3D**, not photorealistic humans. This is
the practical quality/performance balance for an 8 GB RAM development machine.
The design must not imply that a low-memory laptop can generate studio-quality
3D assets or render long episodes quickly.

## Target architecture

1. **Director and screenplay** — existing concept, world bible, character canon,
   screenplay, narrative review, and scene-direction modules.
2. **3D asset library** — reusable original character models, rigs, materials,
   props, and environment assets. Every asset has a stable ID, version, source
   file, visual identity description, and provenance record.
3. **Scene compiler** — converts each validated production shot into a
   render-independent scene specification: actors, actions, marks, camera,
   lighting, environment, dialogue timing, and duration.
4. **Blender adapter** — translates the scene specification into Blender scene
   construction and animation commands. Blender runs headlessly so routine
   rendering does not require the interactive UI.
5. **Shot renderer** — renders bounded PNG frame sequences, one shot at a time.
   Failed shots can be retried without re-rendering the whole episode.
6. **Film assembler** — FFmpeg combines shot sequences, voice, music, effects,
   subtitles, and transitions into the final MP4.
7. **Quality and rights gates** — validate missing frames, duration, audio,
   continuity references, and asset provenance before a publishable status.

## Hardware-aware defaults

- Keep Blender optional and do not add it to Python requirements.
- Start with one character, one simple environment, one camera, and one action.
- Use Eevee, low-poly/stylised meshes, simple materials, baked lighting where
  practical, no cloth/hair/fluid simulations, and no high-resolution textures.
- Use 720p output for initial tests, 24 fps, short shots, and two render threads.
- Render shots independently to PNG sequences; use FFmpeg for final encoding.
- Do not run local language models, Blender's interactive UI, and rendering at
  the same time on the 8 GB machine.
- Treat the 8 GB configuration as a constrained development target, not a
  guarantee of smooth performance. Blender's published minimum memory is 8 GB;
  recommended memory is substantially higher. GPU compatibility and available
  VRAM must be checked on the actual machine before installation/rendering.

## Render backend contract

`modules/video_engine/blender_backend.py` provides the first infrastructure
slice. It runs an existing `.blend` project in background mode, caps render
threads, writes a numbered PNG sequence, applies a timeout, and validates that
the expected non-empty frames exist. It does not create models, rig characters,
author motion, or claim a scene is production-ready.

Example after a Blender scene file has been created:

```python
from modules.video_engine.blender_backend import (
    BlenderRenderBackend,
    BlenderRenderProfile,
)

result = BlenderRenderBackend().render(
    "output/scenes/shot_001.blend",
    "output/renders/shot_001",
    profile=BlenderRenderProfile(
        frame_start=1,
        frame_end=48,
        threads=2,
    ),
)
print(result.frames)
```

## Delivery milestones

### Milestone A — renderer foundation
- [x] Blender background-render adapter and bounded resource profile.
- [x] Unit tests for command construction, failures, timeout contract, and frame
  validation.
- [ ] Detect the local Blender executable and verify GPU/driver compatibility.
- [ ] Build a tiny automated 3D test scene and render a short preview.

### Milestone B — reusable 3D characters
- Build original, recognisable stylised 3D characters.
- Add a reusable skeleton/rig and stable character asset identity.
- Add tested idle, walk, turn, talk, and reaction actions.
- Keep character identity and costume details tied to the existing continuity
  store; do not regenerate a character's appearance for every shot.

### Milestone C — scene compiler and acting
- Convert shot direction into actor blocking, action timing, facial-expression
  cues, and camera movement.
- Add multi-character interaction and shot-to-shot continuity.
- Add Tamil dialogue timing and a phoneme/viseme lip-sync adapter.

### Milestone D — episode assembly and quality
- Render each shot independently and retry failed shots.
- Assemble shots and audio with FFmpeg.
- Add automated technical checks and a manual visual-review gate.
- Keep publishing disabled until rights and quality checks are explicit.

## Non-goals and safeguards

- No paid API, cloud rendering, or large model download is required by this
  architecture.
- No automatic use of unlicensed character models, motion libraries, music, or
  textures. External assets must have verified terms and provenance before use.
- Original procedural modelling does not prove global uniqueness or legal
  clearance; do not imitate recognisable existing characters, films, artists, or
  visual identities.
- A successful Blender process only proves that frames were rendered. It does
  not prove good animation, believable acting, continuity, or publishability.
