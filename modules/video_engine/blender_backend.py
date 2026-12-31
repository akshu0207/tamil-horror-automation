"""Headless Blender animation rendering backend.

This module only launches Blender and validates its rendered frame sequence.
Scene construction, rigging, animation authoring, and FFmpeg assembly are
separate stages so Blender remains an optional external application.
"""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence


@dataclass(frozen=True)
class BlenderRenderProfile:
    """Conservative render limits for machines with about 8 GB of RAM."""

    frame_start: int = 1
    frame_end: int = 24
    threads: int = 2
    timeout_seconds: int = 1800
    output_prefix: str = "frame_"

    def __post_init__(self) -> None:
        if self.frame_start < 1 or self.frame_end < self.frame_start:
            raise ValueError("Blender frame range must be positive and ordered.")
        if not 1 <= self.threads <= 4:
            raise ValueError("Blender thread count must be between 1 and 4.")
        if self.timeout_seconds < 1:
            raise ValueError("Blender timeout must be positive.")
        if not self.output_prefix or Path(self.output_prefix).name != self.output_prefix:
            raise ValueError("Output prefix must be a non-empty filename prefix.")

    @property
    def expected_frames(self) -> int:
        return self.frame_end - self.frame_start + 1


@dataclass(frozen=True)
class BlenderRenderResult:
    project_path: Path
    frame_directory: Path
    frames: tuple[Path, ...]
    command: tuple[str, ...]


class BlenderRenderBackend:
    """Run an existing .blend scene in background mode and collect PNG frames."""

    def __init__(
        self,
        blender_executable: str = "blender",
        *,
        runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
    ) -> None:
        self.blender_executable = blender_executable
        self.runner = runner or subprocess.run

    def _resolve_executable(self) -> str:
        candidate = Path(self.blender_executable).expanduser()
        if candidate.is_file():
            return str(candidate.resolve())
        resolved = shutil.which(self.blender_executable)
        if not resolved:
            raise RuntimeError(
                "Blender was not found. Install Blender or pass its full executable path."
            )
        return resolved

    @staticmethod
    def build_command(
        *,
        executable: str,
        project_path: Path,
        frame_directory: Path,
        profile: BlenderRenderProfile,
    ) -> list[str]:
        output_prefix = frame_directory / profile.output_prefix
        return [
            executable,
            "--background",
            str(project_path),
            "--threads",
            str(profile.threads),
            "--render-output",
            str(output_prefix),
            "--render-format",
            "PNG",
            "--frame-start",
            str(profile.frame_start),
            "--frame-end",
            str(profile.frame_end),
            "--render-anim",
        ]

    def render(
        self,
        project_path: str | Path,
        frame_directory: str | Path,
        *,
        profile: BlenderRenderProfile | None = None,
    ) -> BlenderRenderResult:
        project = Path(project_path).expanduser().resolve()
        if not project.is_file() or project.suffix.lower() != ".blend":
            raise FileNotFoundError(f"Blender project must be an existing .blend file: {project}")

        settings = profile or BlenderRenderProfile()
        output_dir = Path(frame_directory).expanduser().resolve()
        output_dir.mkdir(parents=True, exist_ok=True)
        existing = list(output_dir.glob(f"{settings.output_prefix}*.png"))
        if existing:
            raise FileExistsError(
                "Render output already contains matching PNG frames. Use a fresh output directory."
            )

        executable = self._resolve_executable()
        command = self.build_command(
            executable=executable,
            project_path=project,
            frame_directory=output_dir,
            profile=settings,
        )
        try:
            result = self.runner(
                command,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=settings.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"Blender render exceeded {settings.timeout_seconds} seconds."
            ) from exc

        if result.returncode:
            detail = (result.stderr or result.stdout or "Blender render failed.")[-4000:]
            raise RuntimeError(detail)

        frames: Sequence[Path] = tuple(sorted(output_dir.glob(f"{settings.output_prefix}*.png")))
        if len(frames) != settings.expected_frames:
            raise RuntimeError(
                f"Blender rendered {len(frames)} frames; expected {settings.expected_frames}. "
                "Check the .blend scene frame range and render output settings."
            )
        if any(frame.stat().st_size == 0 for frame in frames):
            raise RuntimeError("Blender produced an empty PNG frame.")

        return BlenderRenderResult(project, output_dir, tuple(frames), tuple(command))
