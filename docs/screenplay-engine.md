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
- `ScreenplayValidator` checks episode identity and metadata, sequential scene
  numbers, declared dialogue speakers, and registered character identity fields.
- `ScreenplayEngine` runs this validation gate before returning a screenplay;
  invalid output is rejected with actionable validation messages.
- The engine can receive a `ContinuityStore` and a `world_id`; it builds the
  approved canon context and passes it to the screenplay provider.
- The hosted screenplay provider includes that context in its generation request
  and is instructed to preserve established character identity, relationships,
  world rules, and canonical events. Non-canonical proposals are not included.
- The offline provider accepts the same context contract but remains a structural
  scaffold; it does not claim to reason creatively over canon.

## Validation boundary

The current validator is deterministic. It can detect structural errors, unknown
speaking characters, metadata mismatches, and changes to registered character
identity fields. It does not yet understand the meaning of arbitrary prose, so it
cannot guarantee detection of plot contradictions, relationship changes described
only in dialogue, or violations of world rules hidden in scene descriptions.
Those require a later semantic review stage and explicit canon-event approval.

## Next development stages

1. Add structured continuity references to scenes and dialogue so relationship
   and world-rule checks do not depend on interpreting free text.
2. Add a separate semantic review provider with clearly labelled findings and
   human approval for proposed canon changes.
3. Persist approved screenplays and connect them to shot planning.
4. Generate production assets only after screenplay quality checks pass.

No model download, paid API, cloud database, or additional Python dependency
is required by this layer.
