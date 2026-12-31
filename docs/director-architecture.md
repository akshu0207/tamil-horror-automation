# Autonomous AI Director — local creative-provider milestone

## Product direction

The Director is the creative decision-maker for a Tamil-first, multi-genre
storytelling and filmmaking system. It selects a genre, proposes episodes, creates
character blueprints, remembers prior work, and will eventually direct production.

## Implemented in this branch

- `models.py`: typed episode pitches and reusable character blueprints.
- `memory.py`: local SQLite persistence for episode history and character identity.
- `core.py`: least-recently-used genre selection and provider orchestration.
- `ollama_provider.py`: local Ollama chat adapter using structured JSON responses.
- `cli.py`: explicit offline or local-model mode selection.
- Tests cover the orchestration, persistence, structured model response parsing,
  invalid schemas, and repeated-title rejection.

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
4. A screenplay agent expands the approved pitch into scenes and dialogue.
5. A scene director creates performance instructions, shot plans, and emotion timelines.
6. Production adapters generate voices, character animation, sound, and the final edit.
7. Quality gates inspect the output before a publishing adapter can upload it.
8. Analytics feed audience signals back into future creative planning.

## Current limitations

The local Ollama adapter generates episode concepts and character blueprints only.
It does not yet generate a complete screenplay, create persistent fictional-world
lore, produce images/video, animate characters, synchronise lips, or publish videos.
Model output can be inconsistent or inaccurate; schema validation and title/name
checks are safeguards, not proof of originality or cultural quality. Human review
remains important before publication.

## Cost and safety boundaries

- Local SQLite and local model inference; no cloud database.
- No paid API is called by this branch.
- No silent paid calls, downloads, or automatic publishing.
- Publishing and external generation remain separate adapters and require explicit
  configuration and safeguards.
- Audience analytics should inform creative decisions, not cause imitation of
  copyrighted characters or repetitive content.
