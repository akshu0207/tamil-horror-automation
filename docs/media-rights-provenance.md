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

The current renderer gate covers scene images and the final audio master. It does
not yet inspect each narration, music, or sound-effect stem at the audio-mixing
stage, nor does it perform reverse-image, audio-fingerprint, or global media
similarity searches. Those checks remain future work. Human rights review is still
required before publication.
