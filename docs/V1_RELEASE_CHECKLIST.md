# V1 release boundary and acceptance checklist

V1 is feature-frozen. Do not add new engines, providers, dashboards, publishing automation, or creative approval stages under the V1 label.

## What V1 delivers

- Autonomous offline/local-model concept, screenplay, narrative review, direction, production blueprint, continuity, and shot-package preparation.
- Aathirai's canonical visual identity and the creator-selected Flow benchmark prompt guidance, including the single-long-black-braid constraint.
- Reference-aware visual briefs, optional separately enabled image generation, deterministic image QC, and an optional local Ollama vision inspector.
- A no-credit-spend Google Flow CLI command-package handoff with per-clip credit caps and exact shot-ID clip ingestion. The third-party gflow-cli browser client is unofficial; commands are not executed by the Director.
- Tamil Edge TTS narration, timed subtitles, five Shorts plus one compilation assembly, technical MP4 QC, rights-policy gating, and a final-review report.
- Explicit approval is required before publishing. The finalizer does not upload or schedule videos.

## V1 acceptance checks

- [x] Full Python test suite passes in GitHub Actions (latest verified run: Python tests #64).
- [x] Offline planning and production artifact/Google Flow package path are implemented.
- [x] Voice generation and FFmpeg assembly path are implemented and covered by tests.
- [x] Technical and rights gates prevent release when required inputs or declarations are missing.
- [x] Finalizer creates a final-review report and requests approval only after all six renders pass technical QC.
- [ ] A real episode has been rendered and reviewed on the creator's machine. This cannot be truthfully marked complete until real generated clips, working FFmpeg/ffprobe, Edge TTS connectivity, and valid source-rights evidence are available.
- [ ] Provider terms and commercial-use permissions have been checked and documented by the creator for every source used.

## External prerequisites (not software defects)

1. The default animation provider prepares Google Flow CLI commands only. The unofficial third-party gflow-cli client is not a Google-supported API; the Director does not automate login, generation, credit spend, polling, or downloads.
2. Still-image prompts/placeholders are not final cinematic artwork. Actual artwork requires the optional image provider or another creator-supplied licensed image source.
3. Edge TTS requires network access. Tamil pronunciation, emotion, and speaker differentiation must be checked in the finished audio.
4. Rendering requires local FFmpeg and ffprobe plus all exact shot-ID clips.
5. Rights declarations must be based on current provider terms and real evidence. The software intentionally blocks rendering until those declarations are supplied.

## Freeze rule

Only fix reproducible V1 defects that fail an acceptance check. Any new capability is V2 and must not be added while claiming V1 is unfinished. A successful automated test run is not a substitute for the real-episode acceptance check above.
