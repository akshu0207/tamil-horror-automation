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
