# Screenplay Engine

The Screenplay Engine expands a persisted `EpisodePitch` into a typed,
scene-by-scene `Screenplay`. It is intentionally independent of any model
vendor or network service.

## Current implementation

- `ScreenplayProvider` is the integration boundary for future creative models.
- `OfflineScreenplayProvider` provides deterministic structural output for
  local development and tests. It is a scaffold, not a claim of AI-quality
  screenplay writing.
- Each scene has a heading, visual action, emotional beat, camera direction,
  sound cues, and optional dialogue lines with delivery notes.
- `ScreenplayEngine` checks episode identity, matching metadata, sequential
  scene numbers, and the presence of dialogue.
- The engine can receive a `ContinuityStore` and a `world_id`; it builds the
  approved canon context and passes it to the screenplay provider.
- The hosted screenplay provider includes that context in its generation request
  and is instructed to preserve established character identity, relationships,
  world rules, and canonical events. Non-canonical proposals are not included.
- The offline provider accepts the same context contract but remains a structural
  scaffold; it does not claim to reason creatively over canon.

## Next development stages

1. Add provider-independent continuity-aware screenplay validation (including
   checking character references and contradictions against canon).
2. Add richer Tamil screenplay validation: character references, dialogue
   coverage, scene continuity, and genre-specific structure.
3. Persist approved screenplays and connect them to shot planning.
4. Generate production assets only after screenplay quality checks pass.

No model download, paid API, cloud database, or additional Python dependency
is required by this layer.
