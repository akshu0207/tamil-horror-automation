# Media rights and provenance gate

## Purpose

The final video renderer now fails closed unless every scene image and the final
audio master has a matching rights record in the scene manifest. This prevents
untracked assets from silently entering a rendered episode.

## Manifest format

Add an `assets` array to each scene manifest. Every referenced scene image and
the final audio file passed to the renderer must have exactly one matching
`path` entry. Paths are resolved relative to the scene manifest (absolute paths
are also accepted).

Example for an original image:

```json
{
  "path": "../assets/visuals/scene_01.png",
  "media_type": "image",
  "rights_basis": "original",
  "creator": "Your name or production team",
  "creation_method": "Created for this production from an original prompt"
}
```

Example for a licensed music track:

```json
{
  "path": "../assets/audio/music.wav",
  "media_type": "audio",
  "rights_basis": "licensed",
  "creator": "Composer or rights holder",
  "license_name": "Exact licence name",
  "license_url": "https://the-provider.example/licence",
  "attribution": "Exact attribution required by the licence, if any"
}
```

Allowed `rights_basis` values:

- `original`: requires `creator` and `creation_method`.
- `licensed`: requires `creator`, `license_name`, and either `license_url`
  or `evidence_ref` (for example, a stored receipt or licence document reference).
- `public_domain`: requires `creator`, `public_domain_basis`, and
  `jurisdiction`. Public-domain status can differ by country and work type.

Unknown, unclear, or undocumented rights are rejected. Do not mark an asset
"original" merely because it was downloaded or generated with a tool. Record the
actual creator and how it was made. For AI-generated media, record the tool/model
and the applicable terms in `creation_method` or supporting evidence.

## What the gate does and does not prove

The validator checks that records are complete and that each input file has a
record. It does **not** independently verify the truth of a creator statement,
licence, attribution, public-domain claim, model terms, or copyright ownership.
A URL in metadata is evidence to review, not automatic proof of commercial rights.
Keep copies of licence terms, receipts, source URLs, prompt/version details, and
creation dates alongside the production record.

## Audio-mixing profile

The audio mixer also fails closed. Every configured input stem must have exactly
one entry in the profile's `assets` array: narration, optional background music,
and every sound effect. Audio profile paths and rights-record paths are resolved
from the repository root (absolute paths are also accepted).

Example:

```json
{
  "narration": "assets/audio/narration.wav",
  "music": "assets/audio/music.wav",
  "sound_effects": [
    {"file": "assets/audio/door.wav", "start": 4, "duration": 2}
  ],
  "assets": [
    {
      "path": "assets/audio/narration.wav",
      "media_type": "audio",
      "rights_basis": "original",
      "creator": "Production team",
      "creation_method": "Recorded and produced for this episode"
    },
    {
      "path": "assets/audio/music.wav",
      "media_type": "audio",
      "rights_basis": "licensed",
      "creator": "Composer or rights holder",
      "license_name": "Exact licence name",
      "license_url": "https://provider.example/licence"
    },
    {
      "path": "assets/audio/door.wav",
      "media_type": "audio",
      "rights_basis": "original",
      "creator": "Production team",
      "creation_method": "Created specifically for this episode"
    }
  ]
}
```

If a stem has no record, has invalid metadata, or is listed more than once,
mixing stops before FFmpeg is invoked. Do not copy this example's claims into a
real production unless they accurately describe the asset and its rights.

The gates validate declared metadata and file-to-record coverage. They do not
independently verify authorship, licence terms, public-domain status, model or
voice-provider terms, copyright ownership, or global uniqueness. They also do
not perform reverse-image, audio-fingerprint, or global media similarity
searches. Human rights review remains necessary before publication.
