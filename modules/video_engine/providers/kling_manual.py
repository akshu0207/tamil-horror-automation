"""Manual Kling adapter; exports prompts but never calls a paid API."""
from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from modules.director.kling_package import KlingPackageBuilder
from modules.video_engine.jobs import AnimationJobStore
from modules.video_engine.providers.base import AnimationJob, AnimationRequest


class KlingManualProvider:
    """Export Kling packages and persist their manual-generation job records.

    This adapter does not authenticate, submit remote jobs, spend credits,
    poll Kling, or download generated media. Its local SQLite store survives
    process restarts and can be injected for tests or custom storage paths.
    """

    provider_id = "kling_manual"

    def __init__(
        self,
        package_builder: KlingPackageBuilder | None = None,
        job_store: AnimationJobStore | None = None,
    ) -> None:
        self.package_builder = package_builder or KlingPackageBuilder()
        self.job_store = job_store or AnimationJobStore()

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
        artifact = package.write_json(request.output_path)
        job_id = f"{self.provider_id}:{request.episode_id}:{uuid4().hex}"
        message = (
            "Prompt package exported. Generate manually in Kling; "
            "no API call or credits were used."
        )
        record = self.job_store.create_job(
            job_id=job_id,
            episode_id=request.episode_id,
            provider=self.provider_id,
            status="awaiting_manual_generation",
            artifact_path=artifact,
            message=message,
            metadata={"shot_count": len(package.shots), "credits_spent": 0},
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
            "The manual Kling adapter cannot download videos. Import the completed video file manually."
        )
