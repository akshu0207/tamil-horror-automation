

### Image-generation provider contract

`modules/director/image_provider.py` defines a provider-neutral request/result contract and an explicit allow-list registry for still-image generation. Requests carry the Director's positive and negative prompts, target aspect ratio, optional identity-reference paths, and asset metadata. Results distinguish queued/failed work from a completed output file. The registry never silently falls back to a hosted provider.

This is an integration boundary, not an image generator: no local ComfyUI adapter or hosted image API is enabled yet, no model is downloaded, and no credits or external calls are made. A future adapter must validate the generated file, preserve provenance, support retries and timeouts, and remain disabled until explicitly configured. The existing visual brief remains the source of character identity prompts and reusable output paths.
