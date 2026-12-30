# Tamil Horror Automation

A quality-first toolkit for producing original Tamil horror shorts. The project currently contains story review/approval utilities, an Edge TTS fallback voice generator, FFmpeg audio mixing, and a vertical-video renderer. Geetha TTS is **not yet integrated into the local pipeline**; its generated WAV samples are retained as development references.

## Current capabilities

- Validate reviewed Tamil story JSON and check it against archived stories.
- Generate fallback Tamil narration with Microsoft Edge TTS (`ta-IN-PallaviNeural`).
- Mix narration, ambience, and timed sound effects with FFmpeg.
- Render a 9:16 MP4 from a sequence of still scene images and a finished audio track.
- Run the existing automated tests with pytest.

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

Update the profile's narration, music, cue timestamps, and output path before production use. Confirm that every music and sound-effect asset is licensed for your intended YouTube use.

## Vertical video rendering

Create a scene manifest using `config/video_scenes.example.json` as a template. Each scene needs an image path and a positive duration. Paths in the manifest are resolved relative to the manifest file. Provide a finished audio master and (optionally) an SRT subtitle file:

```powershell
python -m modules.video_engine.video_renderer `
  --manifest config/my_story_scenes.json `
  --audio output/audio_previews/my_story_mix.mp3 `
  --subtitles output/subtitles/my_story.en.srt `
  --output output/videos/my_story.mp4
```

The renderer scales and center-crops images to 1080x1920 by default, concatenates the scenes, adds optional subtitles, and muxes the audio into an H.264/AAC MP4. Supply original or properly licensed visual assets; AI image generation is a separate stage and is not yet automated here.

## Story format

Reviewed story files should be UTF-8 JSON and include `title`, `hook`, `narration`, `ending`, `concept`, and a non-empty `visual_beats` list. Character/segment narration JSON uses `characters` and `segments`; each segment identifies a `speaker`, `text`, and optional `emotion`.

## Tests

```powershell
python -m pytest -q tests
```

## Important production notes

- The current voice generator uses online Edge TTS. It is not Geetha TTS.
- The Geetha WAV files in `assets/audio/` are sample outputs, not an integrated inference backend.
- The current originality checker is a text-similarity heuristic, not proof that a story is legally or creatively unique. Human review remains required.
- Do not publish automatically. Review the story, narration, visuals, audio mix, and asset licenses before upload.
