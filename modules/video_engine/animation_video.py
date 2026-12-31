"""Optional SVG-frame rasterisation and FFmpeg character-clip rendering."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Protocol

from modules.director.animation_engine import AnimationFrameSequence


class FrameRasterizer(Protocol):
    def rasterize(self, svg_path: Path, png_path: Path, *, width: int, height: int) -> None:
        """Convert one SVG frame into a PNG file."""


class CairoSVGFrameRasterizer:
    """Lazy optional adapter; CairoSVG is not a core project dependency."""

    def rasterize(self, svg_path: Path, png_path: Path, *, width: int, height: int) -> None:
        try:
            import cairosvg
        except ImportError as exc:
            raise RuntimeError(
                "SVG-to-PNG needs optional CairoSVG. Install it with "
                "'python -m pip install cairosvg' in your project venv."
            ) from exc
        cairosvg.svg2png(
            url=str(svg_path),
            write_to=str(png_path),
            output_width=width,
            output_height=height,
        )


class AnimationVideoRenderer:
    """Rasterise a numbered SVG sequence and assemble it into a silent MP4 clip."""

    def __init__(
        self,
        rasterizer: FrameRasterizer | None = None,
        *,
        ffmpeg: str = "ffmpeg",
    ) -> None:
        self.rasterizer = rasterizer or CairoSVGFrameRasterizer()
        self.ffmpeg = ffmpeg

    @staticmethod
    def build_command(
        *,
        frame_pattern: Path,
        fps: int,
        output_path: Path,
        ffmpeg: str = "ffmpeg",
    ) -> list[str]:
        if fps < 1 or fps > 60:
            raise ValueError("FPS must be between 1 and 60.")
        return [
            ffmpeg, "-y",
            "-framerate", str(fps),
            "-i", str(frame_pattern),
            "-an",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "20",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(output_path),
        ]

    def render(
        self,
        sequence: AnimationFrameSequence,
        output_path: str | Path,
        *,
        frame_directory: str | Path | None = None,
        width: int = 640,
        height: int = 800,
    ) -> Path:
        if not sequence.frame_paths:
            raise ValueError("Animation frame sequence cannot be empty.")
        if width < 1 or height < 1:
            raise ValueError("Raster frame dimensions must be positive.")
        if not shutil.which(self.ffmpeg):
            raise RuntimeError("ffmpeg was not found. Install FFmpeg and add it to PATH.")
        source_paths = [Path(item).expanduser().resolve() for item in sequence.frame_paths]
        if any(not item.is_file() for item in source_paths):
            raise FileNotFoundError("One or more SVG animation frames are missing.")
        output = Path(output_path).expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        raster_root = (
            Path(frame_directory).expanduser().resolve()
            if frame_directory is not None
            else output.parent / (output.stem + "_frames")
        )
        raster_root.mkdir(parents=True, exist_ok=True)

        for index, source in enumerate(source_paths, start=1):
            target = raster_root / f"frame_{index:04d}.png"
            self.rasterizer.rasterize(source, target, width=width, height=height)
            if not target.is_file() or target.stat().st_size == 0:
                raise RuntimeError(f"Rasterizer did not create a valid frame: {target}")

        pattern = raster_root / "frame_%04d.png"
        command = self.build_command(
            frame_pattern=pattern,
            fps=sequence.fps,
            output_path=output,
            ffmpeg=self.ffmpeg,
        )
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode:
            raise RuntimeError(result.stderr[-4000:] or "FFmpeg animation render failed.")
        if not output.is_file() or output.stat().st_size == 0:
            raise RuntimeError("FFmpeg did not produce a non-empty animation MP4.")
        return output


class CharacterSceneCompositor(AnimationVideoRenderer):
    """Composite transparent character PNG frames over one still environment."""

    @staticmethod
    def build_composite_command(
        *,
        background_path: Path,
        frame_pattern: Path,
        fps: int,
        output_path: Path,
        canvas_width: int = 1080,
        canvas_height: int = 1920,
        character_width: int = 480,
        character_height: int = 600,
        x: int = 300,
        y: int = 900,
        ffmpeg: str = "ffmpeg",
    ) -> list[str]:
        values = (canvas_width, canvas_height, character_width, character_height)
        if any(value < 1 for value in values):
            raise ValueError("Canvas and character dimensions must be positive.")
        if fps < 1 or fps > 60:
            raise ValueError("FPS must be between 1 and 60.")
        graph = (
            f"[0:v]scale={canvas_width}:{canvas_height}[background];"
            f"[1:v]scale={character_width}:{character_height}[character];"
            f"[background][character]overlay=x={x}:y={y}:shortest=1,"
            "format=yuv420p[composite]"
        )
        return [
            ffmpeg, "-y",
            "-loop", "1", "-framerate", str(fps), "-i", str(background_path),
            "-framerate", str(fps), "-i", str(frame_pattern),
            "-filter_complex", graph,
            "-map", "[composite]", "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-shortest", "-movflags", "+faststart",
            str(output_path),
        ]

    def render_over_background(
        self,
        sequence: AnimationFrameSequence,
        background_path: str | Path,
        output_path: str | Path,
        *,
        frame_directory: str | Path | None = None,
        canvas_width: int = 1080,
        canvas_height: int = 1920,
        character_width: int = 480,
        character_height: int = 600,
        x: int = 300,
        y: int = 900,
    ) -> Path:
        if not Path(background_path).expanduser().is_file():
            raise FileNotFoundError(f"Background image not found: {background_path}")
        if not sequence.frame_paths:
            raise ValueError("Animation frame sequence cannot be empty.")
        if not shutil.which(self.ffmpeg):
            raise RuntimeError("ffmpeg was not found. Install FFmpeg and add it to PATH.")
        sources = [Path(item).expanduser().resolve() for item in sequence.frame_paths]
        if any(not item.is_file() for item in sources):
            raise FileNotFoundError("One or more SVG animation frames are missing.")
        output = Path(output_path).expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        raster_root = (
            Path(frame_directory).expanduser().resolve()
            if frame_directory is not None
            else output.parent / (output.stem + "_frames")
        )
        raster_root.mkdir(parents=True, exist_ok=True)
        for index, source in enumerate(sources, start=1):
            target = raster_root / f"frame_{index:04d}.png"
            self.rasterizer.rasterize(
                source, target, width=640, height=800
            )
            if not target.is_file() or target.stat().st_size == 0:
                raise RuntimeError(f"Rasterizer did not create a valid frame: {target}")
        command = self.build_composite_command(
            background_path=Path(background_path).expanduser().resolve(),
            frame_pattern=raster_root / "frame_%04d.png",
            fps=sequence.fps,
            output_path=output,
            canvas_width=canvas_width,
            canvas_height=canvas_height,
            character_width=character_width,
            character_height=character_height,
            x=x,
            y=y,
            ffmpeg=self.ffmpeg,
        )
        result = subprocess.run(
            command, capture_output=True, text=True,
            encoding="utf-8", errors="replace",
        )
        if result.returncode:
            raise RuntimeError(result.stderr[-4000:] or "FFmpeg scene composite failed.")
        if not output.is_file() or output.stat().st_size == 0:
            raise RuntimeError("FFmpeg did not produce a non-empty composite MP4.")
        return output
