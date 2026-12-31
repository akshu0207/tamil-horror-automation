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


class PillowCharacterFrameRasterizer:
    """Render the project's procedural character SVG frames with Pillow.

    This intentionally supports the character SVG format produced by
    ProceduralSVGProvider rather than claiming to be a general SVG renderer.
    It avoids native Cairo dependencies on Windows.
    """

    def rasterize(self, svg_path: Path, png_path: Path, *, width: int, height: int) -> None:
        try:
            from PIL import Image, ImageDraw, ImageFont
            import xml.etree.ElementTree as ET
            import hashlib
            import math
            import re
        except ImportError as exc:
            raise RuntimeError(
                "Character frame rendering needs Pillow. Install it with "
                "'python -m pip install Pillow'."
            ) from exc

        root = ET.parse(svg_path).getroot()
        title = root.findtext("{*}title") or "Original character"
        description = root.findtext("{*}desc") or "Procedural character"
        name = title.split(" — ", 1)[0]
        digest = hashlib.sha256((name + description).encode("utf-8")).digest()
        accent = (70 + digest[0] % 100, 65 + digest[1] % 90, 115 + digest[2] % 100, 255)
        skin = (169, 120, 93, 255)
        hair = (24, 25, 35, 255) if digest[3] % 2 else (52, 37, 31, 255)
        transparent = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(transparent, "RGBA")
        sx, sy = width / 640.0, height / 800.0

        def p(x: float, y: float) -> tuple[int, int]:
            return round(x * sx), round(y * sy)

        def ellipse(bounds, fill, outline=None, stroke=1):
            x1, y1 = p(bounds[0], bounds[1])
            x2, y2 = p(bounds[2], bounds[3])
            draw.ellipse((x1, y1, x2, y2), fill=fill, outline=outline, width=max(1, round(stroke*sx)))

        def polygon(points, fill):
            draw.polygon([p(x, y) for x, y in points], fill=fill)

        # Motion phase is encoded in the deterministic frame filename.
        match = re.search(r"_(\d{4})\.svg$", svg_path.name)
        frame = max(0, int(match.group(1)) - 1) if match else 0
        svg_text = svg_path.read_text(encoding="utf-8")
        translate_match = re.search(r'transform="translate\\(0\\s+(-?[\\d.]+)\\)"', svg_text)
        rotate_match = re.search(r'transform="rotate\\((-?[\\d.]+)\\s+430\\s+535\\)"', svg_text)
        bob = float(translate_match.group(1)) if translate_match else 0.0
        arm_angle = float(rotate_match.group(1)) if rotate_match else 0.0
        is_afraid = "Q292 420 Q320 380 348 420" in svg_text
        is_happy = "Q280 398 Q320 455 360 398" in svg_text
        is_sad = "Q280 425 Q320 390 360 425" in svg_text

        def shifted(y):
            return y + bob

        polygon([(105, 800), (120, shifted(535)), (245, shifted(500)),
                 (395, shifted(500)), (520, shifted(535)), (535, 800)], accent)
        polygon([(245, shifted(490)), (245, shifted(560)), (320, shifted(625)),
                 (395, shifted(560)), (395, shifted(490)], (205, 195, 180, 230))
        ellipse((190, shifted(165), 450, shifted(495)), skin)
        polygon([(190, shifted(320)), (165, shifted(120)), (320, shifted(125)),
                 (475, shifted(120)), (450, shifted(330)), (420, shifted(220)),
                 (365, shifted(210)), (285, shifted(260)), (190, shifted(235))], hair)
        polygon([(205, shifted(330)), (190, shifted(250)), (220, shifted(205)),
                 (215, shifted(390))], hair)
        polygon([(435, shifted(330)), (450, shifted(250)), (420, shifted(205)),
                 (425, shifted(390))], hair)
        ellipse((320-24, shifted(327), 320-0, shifted(343)), (30, 27, 27, 255))
        ellipse((320+0, shifted(327), 320+24, shifted(343)), (30, 27, 27, 255))

        if is_afraid:
            ellipse((294, shifted(395), 346, shifted(445)), (81, 46, 44, 255))
        elif is_happy:
            draw.arc((*p(280, shifted(370)), *p(360, shifted(455))), 10, 170,
                     fill=(81, 46, 44, 255), width=max(2, round(7*sx)))
        elif is_sad:
            draw.arc((*p(280, shifted(390)), *p(360, shifted(450))), 190, 350,
                     fill=(81, 46, 44, 255), width=max(2, round(7*sx)))
        else:
            draw.line((p(290, shifted(410)), p(350, shifted(410))),
                      fill=(81, 46, 44, 255), width=max(2, round(7*sx)))

        # A simple swinging arm, keeping the character frame transparent.
        shoulder = p(420, shifted(540))
        elbow = p(475 + arm_angle, shifted(590))
        hand = p(465 + arm_angle, shifted(650))
        draw.line((shoulder, elbow, hand), fill=accent, width=max(8, round(48*sx)),
                  joint="curve")
        ellipse((shoulder[0]/sx-22, shoulder[1]/sy-22,
                 shoulder[0]/sx+22, shoulder[1]/sy+22), accent)

        font = ImageFont.load_default()
        try:
            draw.text(p(32, 748), name, fill=(220, 220, 220, 255), font=font)
        except UnicodeEncodeError:
            # Pillow's built-in bitmap font may not contain Tamil glyphs.
            draw.text(p(32, 748), "Original character", fill=(220, 220, 220, 255), font=font)
        png_path.parent.mkdir(parents=True, exist_ok=True)
        transparent.save(png_path, format="PNG")


class AnimationVideoRenderer:
    """Rasterise a numbered SVG sequence and assemble it into a silent MP4 clip."""

    def __init__(
        self,
        rasterizer: FrameRasterizer | None = None,
        *,
        ffmpeg: str = "ffmpeg",
    ) -> None:
        self.rasterizer = rasterizer or PillowCharacterFrameRasterizer()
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
