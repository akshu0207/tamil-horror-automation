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


## Narrative review

`narrative_review.py` provides a separate, replaceable review layer:

- `NarrativeReviewEngine` checks that a review belongs to the requested episode
  and screenplay.
- `OfflineNarrativeReviewer` flags observable warning signs such as repeated
  emotional-beat wording, repeated visual-action wording, identical camera
  direction across scenes, dialogue concentrated in one scene, unused pitched
  characters, and unusually brief hook or ending descriptions.
- Findings include category, code, severity, evidence, and a suggested revision.
- The report includes a transparent heuristic score. It is not a prediction of
  audience reception, and warnings do not automatically block production.
- The reviewer never edits the screenplay or changes fictional-world canon.

This offline reviewer cannot determine whether a plot twist is genuinely clever,
whether a character's choice is psychologically convincing, whether a mystery
is fair, or whether prose semantically violates a world rule. It cannot prove
global originality. Those tasks need a stronger semantic reviewer and/or human
approval. A future provider can implement the `NarrativeReviewer` protocol
without changing the review engine or adding dependencies to the offline path.

Example:

```python
from modules.director.narrative_review import NarrativeReviewEngine

report = NarrativeReviewEngine().review(episode_pitch, screenplay)
print(report.score, report.passed)
for finding in report.findings:
    print(finding.severity, finding.category, finding.message)
    print("Evidence:", finding.evidence)
    print("Suggestion:", finding.suggestion)
```



## Scene Direction Engine

`scene_direction.py` and `direction_engine.py` convert a validated screenplay into a typed production-direction plan:

- Each screenplay scene receives a matching direction entry.
- Shot plans specify shot type, framing, camera movement, subject, purpose, and estimated duration.
- Performance cues specify character blocking, gesture, facial expression, and vocal delivery.
- Scene direction also carries lighting, atmosphere, sound-design cues, and an outgoing transition.
- The validator checks screenplay/episode identity, scene order, shot numbering, and that every directed performer belongs to the episode pitch.

The default `OfflineDirectionProvider` is deliberately deterministic and free. It creates a usable planning scaffold from the screenplay's existing descriptions; it does not invent sophisticated acting or claim to understand cinematic meaning. A future creative provider can implement `DirectionProvider` without changing the engine. This layer does not generate images, animation, lip-sync, or video. Direction plans are currently returned as structured Python objects and are not yet persisted or connected to the renderer.

Example:

```python
from modules.director.direction_engine import SceneDirectionEngine

plan = SceneDirectionEngine().create(episode_pitch, screenplay)
for scene in plan.scenes:
    print(scene.scene_number, scene.location)
    for shot in scene.shots:
        print(shot.number, shot.shot_type, shot.framing, shot.camera_movement)
```

## Production Blueprint Engine

`production_blueprint.py` and `production_blueprint_engine.py` create a render-independent production blueprint from a pitch, screenplay, and validated direction plan.

- Preserve episode, screenplay, and direction-plan IDs for traceability.
- Map directed shots to shot timing, shot type, framing, camera movement, and visual asset keys.
- Carry dialogue in sequence order with speaker, text, and delivery. This is not measured audio timing or lip-sync data.
- Carry scene sound cues and outgoing transitions.
- Declare required environment and reusable character visual assets. Reused character visual requirements are deduplicated by stable character ID.
- New asset requirements begin with `rights_status="pending"`; no asset is silently treated as cleared.

Example:

```python
from modules.director.production_blueprint_engine import ProductionBlueprintEngine

blueprint = ProductionBlueprintEngine().create(episode_pitch, screenplay, direction_plan)
print(blueprint.to_dict())
print("Assets needing review:", blueprint.pending_asset_keys)
```

This stage does not generate images, voices, animation, or sound. It does not verify ownership or licences and does not replace the renderer's fail-closed media-rights gate. The blueprint is a production handoff contract; actual asset files and rights evidence must be supplied and checked by later stages.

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
