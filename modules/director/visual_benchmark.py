"""Extract reusable style-reference frames from a creator-selected character video.

Uses the local ffmpeg executable when available; no Python video dependency or
network call is required. Missing tools/assets are reported, never fabricated.
"""
from __future__ import annotations

import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


DEFAULT_TIMESTAMPS = (0.5, 1.8, 3.2)


@dataclass(frozen=True)
class BenchmarkFrameReport:
    status: str
    video_path: str
    frame_paths: tuple[str, ...]
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def extract_benchmark_frames(
    video_path: str | Path,
    output_directory: str | Path,
    *,
    timestamps: tuple[float, ...] = DEFAULT_TIMESTAMPS,
    ffmpeg_path: str | None = None,
) -> BenchmarkFrameReport:
    """Extract representative JPEG frames, or return a clear non-fatal status."""
    video = Path(video_path)
    output = Path(output_directory)
    if not video.is_file():
        return BenchmarkFrameReport("missing_video", str(video), (), "Benchmark MP4 is not present at the configured path.")
    if not timestamps or any(value < 0 for value in timestamps):
        raise ValueError("timestamps must contain non-negative values.")
    executable = ffmpeg_path or shutil.which("ffmpeg")
    if not executable:
        return BenchmarkFrameReport("ffmpeg_unavailable", str(video), (), "Install FFmpeg and ensure ffmpeg is on PATH to extract reference frames.")
    output.mkdir(parents=True, exist_ok=True)
    frames: list[str] = []
    for index, timestamp in enumerate(timestamps, start=1):
        target = output / f"benchmark-frame-{index:02d}.jpg"
        if target.is_file() and target.stat().st_size > 0:
            frames.append(target.as_posix())
            continue
        command = [
            executable, "-y", "-hide_banner", "-loglevel", "error",
            "-ss", str(timestamp), "-i", str(video),
            "-frames:v", "1", "-q:v", "2", str(target),
        ]
        try:
            completed = subprocess.run(
                command, capture_output=True, text=True, timeout=45, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return BenchmarkFrameReport("extraction_failed", str(video), tuple(frames), str(exc))
        if completed.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
            detail = (completed.stderr or "FFmpeg did not produce a frame.").strip()
            return BenchmarkFrameReport("extraction_failed", str(video), tuple(frames), detail)
        frames.append(target.as_posix())
    return BenchmarkFrameReport("ready", str(video), tuple(frames), "Representative frames extracted/reused.")
