# Autonomous AI Director — multi-genre storytelling and film production

This repository is evolving from a Tamil horror-short toolkit into a **cost-conscious,
multi-genre AI filmmaking system**. The long-term goal is an autonomous Director that
can invent episode concepts, create original characters, remember fictional worlds,
write screenplays, direct scenes, coordinate production, and learn from audience
feedback.

The project is being developed incrementally. Existing Tamil story, voice, audio,
and FFmpeg rendering tools are retained while the Director's creative orchestration
and memory are built around them.

## Current capabilities

- Validate reviewed Tamil story JSON and compare concepts against archived stories.
- Generate fallback Tamil narration with Microsoft Edge TTS (`ta-IN-PallaviNeural`).
- Mix narration, ambience, and timed sound effects with FFmpeg.
- Render a 9:16 MP4 from supplied scene images and a finished audio track.
- Store Director episode concepts and reusable character blueprints in local SQLite.
- Select the least recently used genre from horror, mystery, comedy, fantasy,
  science fiction, drama, romance, and adventure.
- Generate open-ended Tamil-first episode pitches through an optional local Ollama model.
- Keep an offline catalogue provider for deterministic smoke tests.
- Run automated tests with pytest.

## Run the Director

Offline smoke test (no model required):

```powershell
python -m modules.director
```

For open-ended local generation, install and start [Ollama](https://ollama.com/),
then pull a small model. The default configured model is Qwen 2.5 3B:

```powershell
ollama pull qwen2.5:3b
python -m modules.director --provider ollama
```

You can select another model or local server URL:

```powershell
python -m modules.director --provider ollama --model qwen2.5:3b
```

Ollama runs on the user's machine. This adapter uses Python's standard library,
does not require a hosted API key, and does not make paid cloud calls. Model
downloads use disk space and local generation uses RAM/CPU; a 3B quantized model
is the suggested starting point for modest hardware. The offline provider remains
the default so existing workflows do not unexpectedly start model downloads or
consume local resources.

## Director foundation

The Director implementation lives in `modules/director/`:

- `models.py` — typed episode pitches and character blueprints.
- `memory.py` — local SQLite persistence for episode history and character identity.
- `core.py` — genre selection, provider contract, and orchestration.
- `ollama_provider.py` — optional local Ollama adapter with structured JSON output.
- `cli.py` — offline/local-model command-line entry point.
- `tests/test_director_core.py` and `tests/test_ollama_provider.py` — automated tests.

The local model adapter currently generates episode concepts and character
blueprints. Screenplay expansion, persistent fictional-world continuity, visual
generation, character animation, lip-sync, and automatic YouTube publishing are
not yet implemented. A generated concept is a creative draft, not a verified
originality or publication approval.

See [the Director architecture document](docs/director-architecture.md) for the
planned agent workflow, boundaries, and next milestones.

## Cost and privacy principles

- Local-first development and SQLite storage.
- No cloud database or paid API is introduced by the Director.
- External model and media-generation providers must be explicitly configured.
- No silent paid calls or automatic publishing.
- Keep generated videos and local databases out of Git; preserve source code,
  configuration examples, tests, and appropriately licensed assets.

## Requirements

- Python 3.11 or newer
- FFmpeg (including `ffprobe`) installed and available on `PATH`
- Python packages in `requirements.txt`

Install Python dependencies:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
```

Check the local environment:

```powershell
python main.py
ffmpeg -version
ffprobe -version
```

## Audio mixing

The audio mixer reads `config/audio_presets.json`:

```powershell
python modules/audio_engine/audio_mixer.py --profile config/audio_presets.json
```

Update the profile's narration, music, cue timestamps, and output path before
production use. Confirm that every music and sound-effect asset is licensed for
your intended YouTube use.

## Vertical video rendering

Create a scene manifest using `config/video_scenes.example.json` as a template.
Each scene needs an image path and a positive duration. Paths in the manifest are
resolved relative to the manifest file. Provide a finished audio master and
(optionally) an SRT subtitle file:

```powershell
python -m modules.video_engine.video_renderer `
  --manifest config/my_story_scenes.json `
  --audio output/audio_previews/my_story_mix.mp3 `
  --subtitles output/subtitles/my_story.en.srt `
  --output output/videos/my_story.mp4
```

The renderer scales and center-crops images to 1080x1920 by default, concatenates
the scenes, adds optional subtitles, and muxes the audio into an H.264/AAC MP4.
AI visual generation and character animation are separate stages and are not yet
automated here.

## Story format

Reviewed story files should be UTF-8 JSON and include `title`, `hook`,
`narration`, `ending`, `concept`, and a non-empty `visual_beats` list.
Character/segment narration JSON uses `characters` and `segments`; each segment
identifies a `speaker`, `text`, and optional `emotion`.

## Tests

```powershell
python -m pytest -q tests
```

## Production notes

- The current voice generator uses online Edge TTS. It is not Geetha TTS.
- The Geetha WAV files in `assets/audio/` are sample outputs, not an integrated
  inference backend.
- The originality checker is a text-similarity heuristic, not proof of legal or
  creative uniqueness.
- The current renderer uses supplied still images; it does not create moving,
  expressive or lip-synced characters.
- Review generated stories, voices, visuals, audio, and asset licences before
  publishing. Automated publishing will be added only behind explicit safeguards.
