# Visual scene assets

Place one original or properly licensed image per scene here. Use a consistent character design and visual style across a story. The example manifest in `config/video_scenes.example.json` points to this folder. Generated final videos are written under `output/videos/`, which is ignored by Git.


## Visual production status and reference workflow

The local procedural SVG generator creates **placeholders only**. Every SVG
registered by the Director is stored with status `placeholder`, and placeholders
do not count as production-ready or reusable assets.

The Director also writes `visual-production-brief.json` beside those placeholders.
It contains original cinematic 3D anime horror prompts, vertical 9:16 framing,
negative prompts, and canonical character reference paths when the character
profile and reference image are available. This brief is provider-neutral: it
does not call an image-generation service or spend credits.

For an asset to enter production, a human must replace the placeholder with
final artwork, register that artwork, submit it for review, and explicitly
approve it. The asset audit fails closed until that approval is recorded.
