"""Google Flow CLI package adapter.

This adapter prepares shot-specific gflow-cli commands but never executes them.
The third-party gflow-cli tool is an unofficial browser automation client, not a
Google-supported API. Each command has an explicit per-clip credit cap.
"""
from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

from modules.director.google_flow_package import GoogleFlowPackageBuilder
from modules.video_engine.jobs import AnimationJobStore
from modules.video_engine.providers.base import AnimationJob, AnimationRequest


class GoogleFlowCLIProvider:
    """Prepare Google Flow image-to-video commands for deliberate manual execution."""

    provider_id = "google_flow_cli"

    def __init__(
        self,
        package_builder: GoogleFlowPackageBuilder | None = None,
        job_store: AnimationJobStore | None = None,
        *,
        profile: str | None = None,
        model: str = "veo-lite",
        max_credits_per_clip: int = 12,
    ) -> None:
        if not model.strip():
            raise ValueError("Google Flow model is required.")
        if max_credits_per_clip < 1:
            raise ValueError("max_credits_per_clip must be at least 1.")
        self.package_builder = package_builder or GoogleFlowPackageBuilder()
        self.job_store = job_store or AnimationJobStore()
        self.profile = profile or os.getenv("TAMIL_HORROR_FLOW_PROFILE", "flow-test")
        self.model = model
        self.max_credits_per_clip = max_credits_per_clip

    @staticmethod
    def _to_provider_job(record) -> AnimationJob:
        return AnimationJob(
            job_id=record.job_id,
            provider=record.provider,
            status=record.status,
            artifact_path=Path(record.artifact_path) if record.artifact_path else None,
            message=record.message,
            metadata=record.metadata,
        )

    def submit(self, request: AnimationRequest) -> AnimationJob:
        package = self.package_builder.build(
            request.profile,
            episode_id=request.episode_id,
            scenes=request.scenes,
            reference_image=request.reference_image,
            duration_seconds=request.duration_seconds,
            character_profiles=request.character_profiles,
        )
        payload = package.to_dict()
        payload["provider"] = self.provider_id
        # Replace legacy provider metadata inherited from the shared shot builder.
        # Google Flow controls and credit costs are account-specific; never advertise
        # Legacy provider settings or imply that a particular duration is available.
        payload["suggested_settings"] = {
            "mode": "image_to_video",
            "aspect_ratio": "9:16",
            "sound_generation": False,
            "note": (
                "Google Flow image-to-video. Check the current model, duration options, "
                "credit quote, and commercial-use terms in Flow before each generation."
            ),
        }
        payload["provider_notes"] = {
            "client": "gflow-cli",
            "support_status": "unofficial third-party browser automation; not a Google API",
            "execution": "manual; this adapter never launches generation",
            "model": self.model,
            "aspect_ratio": "9:16",
            "duration": "Flow account default; duration flag intentionally omitted",
            "max_credits_per_clip": self.max_credits_per_clip,
            "credit_policy": "Each command is protected by --max-credits; inspect the quote before allowing submission.",
        }

        clip_directory = request.output_path.parent / "clips"
        commands = []
        for shot in package.shots:
            reference = (
                shot.reference_images[0]
                if shot.reference_images
                else package.reference_image
            )
            if not reference:
                raise ValueError(
                    f"Google Flow image-to-video needs a reference image for shot {shot.shot_id}."
                )
            reference_path = Path(reference).expanduser()
            if reference_path.suffix.casefold() not in {".png", ".jpg", ".jpeg", ".webp"}:
                raise ValueError(
                    f"Google Flow shot {shot.shot_id} requires an image reference; "
                    "benchmark videos and other video files are never accepted as references."
                )
            if not reference_path.is_absolute():
                reference_path = (Path.cwd() / reference_path).resolve()
            prompt = shot.prompt
            if shot.negative_prompt:
                prompt += "\n\nAvoid: " + shot.negative_prompt
            prompt += (
                "\n\nON-SCREEN TEXT EXCLUSION: Generate clean cinematic footage only. "
                "Do not create or reproduce visible words, captions, subtitles, title cards, "
                "logos, watermarks, interface elements, or graphic overlays. Ignore any "
                "wording or overlays that may appear in visual style references."
            )
            output_path = (clip_directory / f"{shot.shot_id}.mp4").as_posix()
            argv = [
                "gflow", "video", "i2v", str(reference_path), prompt,
                "--model", self.model,
                "--aspect", "9:16",
                "--count", "1",
                "--max-credits", str(self.max_credits_per_clip),
                "--profile", self.profile,
                "--out-file", output_path,
            ]
            commands.append({
                "shot_id": shot.shot_id,
                "reference_image": str(reference_path),
                "output_file": output_path,
                "argv": argv,
                "duration_flag": None,
                "note": "Run only after checking the current Flow credit quote and available balance.",
            })
        payload["commands"] = commands
        payload["usage_note"] = (
            "Google Flow CLI command package only. Commands are not executed by the Director. "
            "The gflow-cli project is an unofficial third-party browser automation client, not "
            "a Google-supported API. Review the displayed credit quote and provider terms before "
            "each generation. Import completed MP4 files by their exact shot IDs."
        )
        artifact = Path(request.output_path).expanduser()
        artifact.parent.mkdir(parents=True, exist_ok=True)
        import json
        artifact.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        job_id = f"{self.provider_id}:{request.episode_id}:{uuid4().hex}"
        record = self.job_store.create_job(
            job_id=job_id,
            episode_id=request.episode_id,
            provider=self.provider_id,
            status="awaiting_manual_generation",
            artifact_path=artifact,
            message=(
                f"Prepared {len(commands)} Google Flow CLI commands. "
                "No browser automation was launched and no credits were spent."
            ),
            metadata={
                "shot_count": len(commands),
                "credits_spent": 0,
                "max_credits_per_clip": self.max_credits_per_clip,
                "model": self.model,
            },
        )
        return self._to_provider_job(record)

    def get_status(self, job_id: str) -> AnimationJob:
        try:
            record = self.job_store.get_job(job_id)
        except KeyError as exc:
            raise KeyError(f"Unknown animation job: {job_id}") from exc
        if record.provider != self.provider_id:
            raise KeyError(f"Unknown animation job for {self.provider_id}: {job_id}")
        return self._to_provider_job(record)

    def download(self, job_id: str, destination: str | Path) -> Path:
        self.get_status(job_id)
        raise NotImplementedError(
            "Google Flow CLI package jobs do not download automatically. "
            "Save the completed MP4 to the exact output_file in the package."
        )
