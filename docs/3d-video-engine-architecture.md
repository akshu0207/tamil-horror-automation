# Cinematic 3D anime character and film-production architecture

## Product decision

AI Director uses an **asset-first cinematic 3D anime pipeline**. It must not build final
characters by arranging primitive spheres, cones, or other placeholder shapes. Primitive
geometry remains acceptable for blockouts, collision proxies, and technical tests only.

The target is original, expressive, cinematic 3D anime: designed silhouettes, coherent
anatomy, shaped hair, authored clothing, expressive faces, appealing materials, controlled
lighting, and purposeful camera language. The project must not copy existing anime
characters, franchises, scenes, signature costumes, or recognisable visual identities.

The 8 GB RAM / MX150 development machine is a constrained authoring and preview target.
It is not expected to create or render studio-scale scenes or long episodes comfortably.

## Production layers

1. **Character design brief** — continuity-backed character ID, silhouette, face design,
   hair design, costume, palette, personality cues, and explicit forbidden references.
2. **Authored 3D character asset** — coherent production meshes, UVs where needed,
   non-destructive modifiers, designed hair geometry, clothing geometry, authored
   materials, and an editable Blender project.
3. **Character rig** — reusable armature, deformation-ready topology and weight painting,
   facial controls, eye targets, blink controls, brows, and mouth/viseme shapes.
4. **Animation library** — reusable idle, walk, turn, talk, and reaction actions, with
   timing and root-motion conventions documented for shot reuse.
5. **Scene compiler** — maps validated scene direction to character IDs, animation actions,
   performance cues, blocking, camera, lighting, dialogue timing, and environment.
6. **Blender adapter and renderer** — assembles and renders one bounded shot at a time,
   using Eevee previews and measured quality settings.
7. **Film assembler** — FFmpeg combines rendered shots, Tamil dialogue, licensed/original
   sound, subtitles, and transitions.
8. **Quality and rights gates** — verify technical completeness, visual review, continuity,
   provenance, and licence evidence before production can be marked ready.

## Character asset contract

modules/video_engine/character_pipeline.py defines a typed design brief and a JSON
manifest for an authored .blend character. The validator checks:
- Stable character ID matching the Director's character identity.
- Required body, face, hair, and clothing mesh roles.
- A named armature and declared facial controls.
- Idle, walk, turn, talk, and reaction actions.
- Material slots and configurable texture-memory / polygon budgets.
- Provenance fields and a declared originality-review result.
- Existence of the referenced Blender project.

This is a structural readiness gate, **not** a model generator or a visual-quality judge.
It cannot inspect mesh topology, weight painting, deformation, animation appeal, global
uniqueness, actual ownership, or licence terms. Those require Blender-side inspection,
visual review, and evidence review. A declared originality review is not legal clearance.

## Hardware-aware defaults

- Blender remains an optional external application; do not add it to Python requirements.
- Start with one character, one small environment, one camera, and one action.
- Use Eevee for previews, modest material complexity, simple lighting, and limited
  texture sizes. Measure GPU/CPU performance before selecting final settings.
- Keep the initial character target around 25k-35k polygons and texture memory below
  512 MB; these are project budgets, not Blender guarantees.
- Start with 640x360 previews, 24 fps, short shots, and two render threads. Move to
  720p only after measured stability.
- Avoid cloth, hair, fluid, volumetric, and high-sample simulations on the 8 GB laptop.
  Use authored hair meshes, modeled clothing folds, and baked/simple lighting instead.
- Render independent shots to PNG sequences, then assemble with FFmpeg.
- Do not run Blender rendering alongside local language models or other memory-heavy work.

## What the character workflow is not

- The former SVG/Pillow renderer is a deprecated prototype and must not be used for
  cinematic character production.
- Primitive-based Blender test characters are blockouts only, not final character assets.
- Procedural mesh generation can help create base meshes and tooling, but does not
  automatically produce appealing anatomy, topology, rig deformation, or art direction.
- No free tool guarantees automatic studio-quality anime generation on this hardware.
  Build quality through reusable authored assets, careful rigging, animation, and shot craft.

## Delivery milestones

### Milestone A — Blender renderer foundation
- [x] Headless Blender adapter, bounded thread profile, timeout, and PNG validation.
- [x] Local Blender launch and tiny Eevee test render verified by the developer.
- [ ] GPU/driver selection and render-device verification.
- [ ] Repeatable low-memory preview benchmark.

### Milestone B — character asset contract
- [x] Stable original anime design brief and asset manifest contract.
- [x] Structural validator for mesh roles, rig controls, actions, resource budgets,
  provenance fields, and .blend file existence.
- [ ] Blender-side inspection of actual mesh objects, armature, actions, and materials.
- [ ] Human visual review of silhouette, face, hair, costume, and originality.

### Milestone C — first production character
- [ ] Create a coherent, authored base mesh with production topology.
- [ ] Design custom face, hair clumps, costume, UVs, and anime materials.
- [ ] Rig deformation-ready body mesh and facial controls; validate deformations.
- [ ] Create and review idle, walk, turn, talk, and reaction animation actions.
- [ ] Save a reusable character .blend asset and approved manifest.

### Milestone D — directed film shots
- [ ] Compile shot direction into actor blocking, action timing, and camera movement.
- [ ] Add multi-character interaction and shot-to-shot continuity.
- [ ] Add Tamil phoneme/viseme timing and facial acting.
- [ ] Render bounded shots, assemble sound and picture, and run quality/rights gates.

## Rights and originality safeguards

Use original character briefs, geometry, textures, costumes, dialogue, and audio, or assets
whose licences and provenance are explicitly reviewed. Do not ask generators to reproduce
existing franchises or named characters. Text prompts and archive similarity checks cannot
prove global uniqueness. Human review and actual licence evidence remain necessary.
