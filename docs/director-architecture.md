# Autonomous AI Director — foundation

## Product direction

The project is evolving from a Tamil horror-short production toolkit into a
multi-genre autonomous storytelling and filmmaking system. The Director is the
creative decision-maker: it selects a genre, proposes episodes, creates character
blueprints, remembers prior work, and eventually directs the production pipeline.

## Current implementation in this branch

- `modules/director/models.py`: typed episode pitches and reusable character blueprints.
- `modules/director/memory.py`: local SQLite storage for episode history and character identity.
- `modules/director/core.py`: genre selection, creative-provider contract, orchestration, and a
  small offline concept provider for smoke tests.
- `tests/test_director_core.py`: tests for genre choice, persistence, and validation.

The offline provider is deliberately labelled as a development fallback. It is a
small fixed catalogue, **not** an AI model and not evidence of autonomous creative
intelligence. The provider interface is the seam where a local or hosted language
model can be integrated later.

## Planned production flow

1. Director policy chooses a genre using creative history and configurable constraints.
2. A creative provider proposes an episode concept and character blueprints.
3. Continuity and originality checks evaluate the proposal against persistent memory.
4. A screenplay agent expands the approved pitch into scenes and dialogue.
5. A scene director creates performance instructions, shot plans, and emotion timelines.
6. Production adapters generate voices, character animation, sound, and the final edit.
7. Quality gates inspect the output before a publishing adapter can upload it.
8. Analytics feed audience signals back into future creative planning.

## Cost and safety boundaries

- Local SQLite; no cloud database.
- No new runtime dependency is required for the Director foundation.
- No paid API is called by this branch.
- Publishing and external generation remain separate adapters and require explicit
  configuration. The system must not silently publish or incur costs.
- Audience analytics should inform creative decisions, not cause imitation of
  copyrighted characters or repetitive content.

## Next engineering milestones

1. Add a real creative-model adapter behind `CreativeProvider`, with a clearly
   configured offline mode and explicit cost controls.
2. Add continuity retrieval for returning characters and fictional worlds.
3. Add screenplay and scene-direction schemas with validation.
4. Connect approved story artefacts to voice, visual, animation, and video engines.
5. Add quality gates, job state, retry handling, and a manual emergency stop.
