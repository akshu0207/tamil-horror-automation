"""Manual Kling adapter; exports prompts but never calls a paid API."""
from __future__ import annotations
from pathlib import Path
from modules.director.kling_package import KlingPackageBuilder
from modules.video_engine.providers.base import AnimationJob, AnimationRequest

class KlingManualProvider:
    """Adapt the existing Kling package exporter to the provider contract.

    This adapter does not authenticate, submit remote jobs, spend credits,
    poll Kling, or download generated media. Jobs await manual generation.
    """
    provider_id = "kling_manual"

    def __init__(self, package_builder: KlingPackageBuilder | None = None) -> None:
        self.package_builder = package_builder or KlingPackageBuilder()
        self._jobs: dict[str, AnimationJob] = {}

    def submit(self, request: AnimationRequest) -> AnimationJob:
        package = self.package_builder.build(
            request.profile, episode_id=request.episode_id, scenes=request.scenes,
            reference_image=request.reference_image, duration_seconds=request.duration_seconds,
        )
        artifact = package.write_json(request.output_path)
        job = AnimationJob(
            job_id=f"{self.provider_id}:{request.episode_id}",
            provider=self.provider_id,
            status="awaiting_manual_generation",
            artifact_path=artifact,
            message="Prompt package exported. Generate manually in Kling; no API call or credits were used.",
            metadata={"shot_count": len(package.shots), "credits_spent": 0},
        )
        self._jobs[job.job_id] = job
        return job

    def get_status(self, job_id: str) -> AnimationJob:
        try:
            return self._jobs[job_id]
        except KeyError as exc:
            raise KeyError(f"Unknown animation job: {job_id}") from exc

    def download(self, job_id: str, destination: str | Path) -> Path:
        self.get_status(job_id)
        raise NotImplementedError(
            "The manual Kling adapter cannot download videos. Import the completed video file manually."
        )
