"""Deterministic import of manually downloaded animation clips by exact shot ID.

The importer never logs into a provider or spends credits. It matches files
only by explicit shot IDs so clips are never silently assigned to the wrong scene.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path
from typing import Any

SUPPORTED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}


def _load_package(path: str | Path) -> dict[str, Any]:
    package_path = Path(path).expanduser()
    try:
        package = json.loads(package_path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise
    except json.JSONDecodeError as exc:
        raise ValueError(f"animation package is not valid JSON: {package_path}") from exc
    if not isinstance(package, dict) or not isinstance(package.get("shots"), list):
        raise ValueError("animation package must contain a shots array.")
    if not package["shots"]:
        raise ValueError("animation package contains no shots.")
    if not package.get("episode_id"):
        raise ValueError("animation package must contain an episode_id.")
    return package


def _shot_id(value: Any) -> str:
    shot_id = str(value or "").strip()
    if not shot_id or not re.fullmatch(r"[A-Za-z0-9_-]+", shot_id):
        raise ValueError(f"Unsafe or missing shot_id in animation package: {value!r}")
    return shot_id


def import_video_clips(
    package_path: str | Path,
    inbox_directory: str | Path = "input/flow",
    output_directory: str | Path = "output/assets/clips",
    manifest_path: str | Path = "output/production/clip-manifest.json",
    *,
    provider: str = "google_flow",
) -> dict[str, Any]:
    """Match downloaded files to package shots and write an explicit import manifest.

    Accepted filenames are exactly '<shot_id>.<ext>' or
    '<shot_id>__<descriptive-name>.<ext>'. Ambiguous matches are reported, never
    guessed. The function copies matched clips; it does not modify source downloads.
    """
    package = _load_package(package_path)
    inbox = Path(inbox_directory).expanduser()
    output = Path(output_directory).expanduser()
    manifest_file = Path(manifest_path).expanduser()
    if not inbox.is_dir():
        raise FileNotFoundError(f"animation download inbox does not exist: {inbox}")

    shot_specs: dict[str, dict[str, Any]] = {}
    for item in package["shots"]:
        if not isinstance(item, dict):
            raise ValueError("Every animation shot entry must be an object.")
        shot_id = _shot_id(item.get("shot_id"))
        if shot_id in shot_specs:
            raise ValueError(f"Duplicate shot_id in animation package: {shot_id}")
        duration = int(item.get("duration_seconds", 0))
        if duration <= 0:
            raise ValueError(f"Shot {shot_id} has an invalid duration.")
        shot_specs[shot_id] = item

    candidates = [
        path for path in inbox.rglob("*")
        if path.is_file() and path.suffix.casefold() in SUPPORTED_VIDEO_EXTENSIONS
    ]
    matches: dict[str, list[Path]] = {shot_id: [] for shot_id in shot_specs}
    unmatched: list[str] = []
    for candidate in candidates:
        stem = candidate.stem
        matched_id = next((
            shot_id for shot_id in shot_specs
            if stem.casefold() == shot_id.casefold()
            or stem.casefold().startswith(shot_id.casefold() + "__")
        ), None)
        if matched_id is None:
            unmatched.append(str(candidate))
        else:
            matches[matched_id].append(candidate)

    output.mkdir(parents=True, exist_ok=True)
    imported: list[dict[str, Any]] = []
    missing: list[str] = []
    duplicates: dict[str, list[str]] = {}
    for shot_id, spec in shot_specs.items():
        files = sorted(matches[shot_id], key=lambda item: str(item).casefold())
        if not files:
            missing.append(shot_id)
            continue
        if len(files) > 1:
            duplicates[shot_id] = [str(path) for path in files]
            continue
        source = files[0]
        target = output / f"{shot_id}{source.suffix.casefold()}"
        shutil.copy2(source, target)
        imported.append({
            "shot_id": shot_id,
            "path": str(target.resolve()),
            "source_path": str(source.resolve()),
            "duration_seconds": int(spec["duration_seconds"]),
            "status": "imported",
        })

    manifest = {
        "schema_version": 1,
        "episode_id": package["episode_id"],
        "provider": f"{provider}_import",
        "package_path": str(Path(package_path).expanduser()),
        "inbox_directory": str(inbox.resolve()),
        "output_directory": str(output.resolve()),
        "clips": imported,
        "missing_shot_ids": missing,
        "ambiguous_shots": duplicates,
        "unmatched_files": unmatched,
        "ready_for_assembly": len(imported) == len(shot_specs) and not missing and not duplicates,
        "limitations": [
            "Matching is exact by shot ID; unmatched or ambiguous clips are never assigned automatically.",
            "This manifest records file placement, not licensing or commercial-use clearance.",
            "A completed video render still requires an audio master, subtitles where applicable, and valid rights metadata.",
        ],
    }
    manifest_file.parent.mkdir(parents=True, exist_ok=True)
    manifest_file.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Import manually downloaded animation clips by exact AI Director shot IDs."
    )
    parser.add_argument("--package", required=True, help="AI Director animation package JSON")
    parser.add_argument("--inbox", default="input/flow", help="Folder containing downloaded animation clips")
    parser.add_argument("--output", default="output/assets/clips", help="Managed clip destination")
    parser.add_argument("--manifest", default="output/production/clip-manifest.json")
    args = parser.parse_args()
    result = import_video_clips(args.package, args.inbox, args.output, args.manifest)
    print(f"Imported: {len(result['clips'])}")
    print(f"Missing shots: {len(result['missing_shot_ids'])}")
    print(f"Ambiguous shots: {len(result['ambiguous_shots'])}")
    print(f"Manifest: {args.manifest}")
    return 0 if result["ready_for_assembly"] else 2




def import_kling_clips(
    package_path: str | Path,
    inbox_directory: str | Path = "input/kling",
    output_directory: str | Path = "output/assets/clips",
    manifest_path: str | Path = "output/production/clip-manifest.json",
) -> dict[str, Any]:
    """Backward-compatible wrapper for historical animation package imports."""
    return import_video_clips(
        package_path, inbox_directory, output_directory, manifest_path, provider="kling_manual"
    )


if __name__ == "__main__":
    raise SystemExit(main())
