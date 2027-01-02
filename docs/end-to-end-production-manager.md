# End-to-end production manager

The current animation provider is **Google Flow only**. The Director prepares guarded `gflow-cli` image-to-video commands; it does not log in, submit jobs, spend credits, poll generations, or download clips. The third-party CLI is an unofficial browser automation client, not a Google-supported API.

## Production flow

1. Run the Director with `--provider offline` or a separately configured creative provider. The pipeline creates the concept, screenplay, narrative review, direction, continuity and production blueprint.
2. The default animation provider exports one Google Flow command per shot to `output/flow/<episode-id>.json`. Commands use the canonical character image, portrait framing and a per-clip credit cap. No provider credits are spent during export.
3. Inspect the current Flow model options and displayed credit quote before manually running any command. The Director does not execute the commands.
4. Save generated MP4 clips using their exact shot IDs in `input/flow`.
5. Run `modules.production_manager.complete_episode` with the production artifact and Google Flow package. The importer matches clips by exact shot ID and refuses ambiguous matches.
6. Complete the reusable source-rights policy using current provider evidence. The finalizer then generates narration and subtitles, renders five Shorts and one compilation, runs technical checks, and creates a final-review report.
7. Review the finished MP4 files. Publishing is not performed by the finalizer.

## Credit planning

The Google Flow forecast uses only a manually verified balance saved in the local Production Desk. Enter the current balance, expiry and actual cost shown for the selected Flow model/settings. The forecast never assumes a universal free-credit grant and never submits generations.

Run it with:

```powershell
python -m modules.production_manager.google_flow_forecast `
  --start-date 2027-01-01 `
  --credits-per-generation 12 `
  --unique-clips-per-week 5 `
  --attempts-per-clip 1
```

Replace the example cost with the current Flow quote before relying on the forecast. The planner is advisory and does not reserve or spend credits.

## Important limitations

- The `gflow-cli` client is unofficial third-party browser automation and may break if Google Flow changes its interface or backend.
- A local benchmark video is style-only metadata. It is never extracted or attached to image-generation requests or Google Flow shot commands. Only approved still-image references may be used for character identity.
- Every Google Flow prompt explicitly prohibits visible text, captions, subtitles, title cards, logos, watermarks, interface elements and graphic overlays. Video files are rejected as image-to-video reference inputs.
- Provider terms and monetized-use rights must be checked for the actual account and current generation settings. The rights gate blocks rendering until the required evidence-based declarations are present.
- A successful test suite cannot verify account access, credit availability, commercial-use permissions, Edge TTS connectivity or a real rendered episode.
