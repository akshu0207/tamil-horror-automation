"""Automatic Google Flow image-to-video execution through the local gflow CLI.

The CLI is an unofficial third-party browser client, not a Google API. Each
shot is submitted sequentially with a hard credit quote cap. Uncertain failures
are never retried automatically because the provider may already have billed.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

from modules.director.google_flow_package import GoogleFlowPackageBuilder
from modules.video_engine.jobs import AnimationJobStore
from modules.video_engine.providers.base import AnimationJob, AnimationRequest


class GoogleFlowCLIProvider:
    """Generate and collect every shot using the locally authenticated gflow profile."""

    provider_id = "google_flow_cli"

    def __init__(
        self,
        package_builder: GoogleFlowPackageBuilder | None = None,
        job_store: AnimationJobStore | None = None,
        *,
        profile: str | None = None,
        model: str = "veo-lite",
        max_credits_per_clip: int = 3,
        max_total_credits: int = 30,
        command_timeout_seconds: int = 900,
    ) -> None:
        if not model.strip():
            raise ValueError("Google Flow model is required.")
        if max_credits_per_clip < 1 or max_total_credits < 1:
            raise ValueError("max_credits_per_clip and max_total_credits must be at least 1.")
        if command_timeout_seconds < 60:
            raise ValueError("command_timeout_seconds must be at least 60.")
        self.package_builder = package_builder or GoogleFlowPackageBuilder()
        self.job_store = job_store or AnimationJobStore()
        self.profile = profile or os.getenv("TAMIL_HORROR_FLOW_PROFILE", "default")
        self.model = model
        self.max_credits_per_clip = max_credits_per_clip
        self.max_total_credits = max_total_credits
        self.command_timeout_seconds = command_timeout_seconds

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

    @staticmethod
    def _resolve_reference(shot, project_root: Path) -> Path:
        for value in shot.reference_images:
            candidate = Path(value).expanduser()
            if candidate.suffix.casefold() in {".mp4", ".mov", ".m4v", ".avi"}:
                raise ValueError(
                    "Google Flow image-to-video cannot use a benchmark video as a start frame; "
                    "provide an image reference instead."
                )
            if not candidate.is_absolute():
                candidate = project_root / candidate
            if candidate.is_file() and candidate.suffix.casefold() in {".png", ".jpg", ".jpeg", ".webp"}:
                return candidate.resolve()

        # Scene key art is the safe fallback when a supporting character has no
        # generated reference sheet yet. Never pass a missing placeholder path to Flow.
        match = re.match(r"scene-(\d+)", shot.shot_id)
        if match:
            scene_number = int(match.group(1))
            for suffix in (".jpg", ".jpeg", ".png", ".webp"):
                candidate = project_root / "assets" / "visuals" / f"scene_{scene_number:02d}{suffix}"
                if candidate.is_file():
                    return candidate.resolve()
        raise ValueError(
            f"No existing image reference for {shot.shot_id}; character references and "
            "assets/visuals/scene_NN images were both checked."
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
        payload["suggested_settings"] = {
            "mode": "image_to_video",
            "aspect_ratio": "9:16",
            "sound_generation": False,
            "note": "Google Flow image-to-video; use the saved image references and per-shot credit caps.",
        }
        payload["provider_notes"] = {
            "client": "gflow-cli",
            "support_status": "unofficial third-party browser automation; not a Google API",
            "execution": "automatic, sequential, local process",
            "model": self.model,
            "profile": self.profile,
            "aspect_ratio": "9:16",
            "max_credits_per_clip": self.max_credits_per_clip,
            "max_total_credits": self.max_total_credits,
            "credit_policy": "Worst-case per-shot caps are reserved against one episode budget; gflow refuses unreadable or over-cap quotes before submit.",
        }

        artifact = Path(request.output_path).expanduser()
        artifact.parent.mkdir(parents=True, exist_ok=True)
        clip_directory = artifact.parent / "clips" / request.episode_id
        clip_directory.mkdir(parents=True, exist_ok=True)
        project_root = Path.cwd()
        commands = []
        for shot in package.shots:
            reference = self._resolve_reference(shot, project_root)
            output_path = clip_directory / f"{shot.shot_id}.mp4"
            prompt = shot.prompt
            if shot.negative_prompt:
                prompt += "\n\nAvoid: " + shot.negative_prompt
            prompt += (
                "\n\nON-SCREEN TEXT EXCLUSION: Generate clean cinematic footage only. "
                "Do not create visible words, captions, subtitles, title cards, logos, "
                "watermarks, interfaces, graphic overlays, or typography."
            )
            argv = [
                "gflow", "video", "i2v", "--initial-frame", str(reference),
                prompt, "--model", self.model, "--aspect", "9:16",
                "--count", "1", "--max-credits",
                str(min(self.max_credits_per_clip, self.max_total_credits)),
                "--profile", self.profile, "--out-file", str(output_path),
            ]
            commands.append({
                "shot_id": shot.shot_id,
                "reference_image": str(reference),
                "output_file": str(output_path),
                "prompt": prompt,
                "argv": argv,
            })

        payload["commands"] = commands
        payload["usage_note"] = (
            "Automatically executed sequentially by the unofficial gflow-cli client. "
            "Completed MP4 files are saved under output/flow/clips/<episode_id>. "
            "The final rendered video still requires creator review before publishing."
        )
        artifact.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        job_id = f"{self.provider_id}:{request.episode_id}:{uuid4().hex}"
        record = self.job_store.create_job(
            job_id=job_id,
            episode_id=request.episode_id,
            provider=self.provider_id,
            status="queued",
            artifact_path=artifact,
            message=f"Queued {len(commands)} Google Flow shots.",
            metadata={
                "shot_count": len(commands),
                "completed_shots": [],
                "failed_shot": None,
                "max_credits_per_clip": self.max_credits_per_clip,
                "max_total_credits": self.max_total_credits,
                "reserved_credit_budget": 0,
                "profile": self.profile,
                "model": self.model,
            },
        )
        self.job_store.transition(job_id, "running", message="Submitting shots to Google Flow sequentially.")

        completed: list[str] = []
        reserved_budget = 0
        active_shot: str | None = None
        try:
            for command in commands:
                active_shot = command["shot_id"]
                output_path = Path(command["output_file"])
                if output_path.is_file() and output_path.stat().st_size > 0:
                    # Treat prior clips as having consumed their full cap so a
                    # resumed episode cannot exceed its original worst-case budget.
                    reserved_budget += min(
                        self.max_credits_per_clip,
                        max(0, self.max_total_credits - reserved_budget),
                    )
                    completed.append(command["shot_id"])
                    continue

                cap = min(self.max_credits_per_clip, self.max_total_credits - reserved_budget)
                if cap < 1:
                    raise RuntimeError(
                        f"Episode credit budget exhausted before {command['shot_id']}; "
                        f"{len(completed)}/{len(commands)} clips are already available."
                    )
                # Reserve the full cap, not an optimistic estimate of actual spend.
                reserved_budget += cap
                argv = [
                    *command["argv"][:command["argv"].index("--max-credits")],
                    str(cap),
                    *command["argv"][command["argv"].index("--max-credits") + 2:],
                ]
                result = subprocess.run(
                    argv,
                    input="y\n",
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=self.command_timeout_seconds,
                    check=False,
                )
                if result.returncode != 0:
                    details = (result.stderr or result.stdout or "gflow exited without diagnostic text").strip()
                    raise RuntimeError(
                        f"Google Flow failed for {command['shot_id']} (exit {result.returncode}). "
                        f"No automatic retry was attempted because billing may be uncertain. {details[-2500:]}"
                    )
                if not output_path.is_file() or output_path.stat().st_size == 0:
                    raise RuntimeError(
                        f"gflow reported success for {command['shot_id']} but did not create "
                        f"the expected MP4: {output_path}"
                    )
                completed.append(command["shot_id"])
                self.job_store.transition(
                    job_id,
                    "running",
                    message=f"Generated {len(completed)}/{len(commands)} clips.",
                    metadata_updates={
                        "completed_shots": completed,
                        "reserved_credit_budget": reserved_budget,
                    },
                )

            record = self.job_store.transition(
                job_id,
                "completed",
                message=f"Generated and collected {len(completed)} Google Flow clips.",
                metadata_updates={
                    "completed_shots": completed,
                    "clip_files": [command["output_file"] for command in commands],
                    "reserved_credit_budget": reserved_budget,
                },
            )
        except Exception as exc:
            record = self.job_store.transition(
                job_id,
                "failed",
                message=str(exc),
                metadata_updates={
                    "completed_shots": completed,
                    "failed_shot": active_shot,
                    "reserved_credit_budget": reserved_budget,
                    "automatic_retry": False,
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
        job = self.get_status(job_id)
        if job.status != "completed":
            raise RuntimeError(f"Animation job is not complete: {job.status}")
        files = [Path(value) for value in job.metadata.get("clip_files", [])]
        if not files or any(not path.is_file() for path in files):
            raise FileNotFoundError("One or more generated Flow clips are missing.")
        target = Path(destination).expanduser()
        if len(files) == 1 and target.suffix.casefold() == ".mp4":
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(files[0], target)
            return target
        target.mkdir(parents=True, exist_ok=True)
        for source in files:
            shutil.copy2(source, target / source.name)
        return target
