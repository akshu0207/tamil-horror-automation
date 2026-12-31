from pathlib import Path
import subprocess

import pytest

from modules.video_engine.blender_backend import (
    BlenderRenderBackend,
    BlenderRenderProfile,
)


def make_project(tmp_path):
    project = tmp_path / "scene.blend"
    project.write_bytes(b"blend-project")
    return project


def test_profile_uses_conservative_defaults():
    profile = BlenderRenderProfile()
    assert profile.threads == 2
    assert profile.expected_frames == 24


@pytest.mark.parametrize(
    "kwargs",
    [
        {"frame_start": 0},
        {"frame_start": 10, "frame_end": 9},
        {"threads": 0},
        {"threads": 5},
        {"timeout_seconds": 0},
        {"output_prefix": "../frames"},
    ],
)
def test_profile_rejects_invalid_limits(kwargs):
    with pytest.raises(ValueError):
        BlenderRenderProfile(**kwargs)


def test_build_command_uses_background_png_sequence(tmp_path):
    command = BlenderRenderBackend.build_command(
        executable="blender.exe",
        project_path=tmp_path / "scene.blend",
        frame_directory=tmp_path / "frames",
        profile=BlenderRenderProfile(frame_start=3, frame_end=8, threads=2),
    )
    assert command[:3] == ["blender.exe", "--background", str(tmp_path / "scene.blend")]
    assert command[command.index("--threads") + 1] == "2"
    assert command[command.index("--render-format") + 1] == "PNG"
    assert command[-3:] == ["--frame-end", "8", "--render-anim"]


def test_render_collects_expected_frames(tmp_path, monkeypatch):
    project = make_project(tmp_path)
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        output_prefix = Path(command[command.index("--render-output") + 1])
        for frame_number in range(1, 4):
            Path(f"{output_prefix}{frame_number:04d}.png").write_bytes(b"png")
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(
        "modules.video_engine.blender_backend.shutil.which",
        lambda _: "C:/Blender/blender.exe",
    )
    backend = BlenderRenderBackend(runner=fake_run)
    result = backend.render(
        project,
        tmp_path / "rendered",
        profile=BlenderRenderProfile(frame_start=1, frame_end=3),
    )
    assert len(result.frames) == 3
    assert all(path.read_bytes() == b"png" for path in result.frames)
    assert calls[0][1]["timeout"] == 1800
    assert calls[0][1]["check"] is False


def test_render_rejects_non_blend_project(tmp_path):
    bad_project = tmp_path / "scene.py"
    bad_project.write_text("pass", encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="existing .blend"):
        BlenderRenderBackend().render(bad_project, tmp_path / "frames")


def test_render_rejects_missing_blender(tmp_path, monkeypatch):
    project = make_project(tmp_path)
    monkeypatch.setattr("modules.video_engine.blender_backend.shutil.which", lambda _: None)
    with pytest.raises(RuntimeError, match="Blender was not found"):
        BlenderRenderBackend().render(project, tmp_path / "frames")


def test_render_rejects_existing_output_frames(tmp_path, monkeypatch):
    project = make_project(tmp_path)
    output = tmp_path / "frames"
    output.mkdir()
    (output / "frame_0001.png").write_bytes(b"old")
    monkeypatch.setattr(
        "modules.video_engine.blender_backend.shutil.which",
        lambda _: "blender.exe",
    )
    with pytest.raises(FileExistsError, match="fresh output directory"):
        BlenderRenderBackend(runner=lambda *_args, **_kwargs: None).render(
            project, output
        )


def test_render_reports_nonzero_blender_exit(tmp_path, monkeypatch):
    project = make_project(tmp_path)
    monkeypatch.setattr(
        "modules.video_engine.blender_backend.shutil.which",
        lambda _: "blender.exe",
    )

    def failed(command, **kwargs):
        return subprocess.CompletedProcess(command, 1, "", "render failed")

    with pytest.raises(RuntimeError, match="render failed"):
        BlenderRenderBackend(runner=failed).render(
            project, tmp_path / "frames",
            profile=BlenderRenderProfile(frame_start=1, frame_end=1),
        )
