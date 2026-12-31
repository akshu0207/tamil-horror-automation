"""Local media registration with integrity hashes and rights-review metadata."""
from __future__ import annotations

import hashlib
import mimetypes
from pathlib import Path

from modules.production_manager.store import ProductionStore


SUPPORTED_EXTENSIONS = {
    ".mp4", ".mov", ".mkv", ".webm", ".avi",
    ".mp3", ".wav", ".m4a", ".aac", ".ogg",
    ".png", ".jpg", ".jpeg", ".webp",
    ".srt", ".vtt",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class MediaLibrary:
    """Register existing local media without moving or modifying source files."""

    def __init__(self, store: ProductionStore) -> None:
        self.store = store

    def register(
        self,
        *,
        episode_id: int,
        asset_key: str,
        source_path: str | Path,
        rights_status: str = "unverified",
        source_notes: str = "",
    ) -> dict[str, object]:
        path = Path(source_path).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Media file does not exist: {path}")
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported media extension: {path.suffix}")
        media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        digest = _sha256(path)
        asset_id = self.store.import_footage(
            episode_id, asset_key, str(path), media_type,
            rights_status=rights_status, source_notes=source_notes,
            sha256=digest, file_size_bytes=path.stat().st_size,
        )
        return {
            "asset_id": asset_id, "asset_key": asset_key, "file_path": str(path),
            "media_type": media_type, "sha256": digest,
            "file_size_bytes": path.stat().st_size, "rights_status": rights_status,
            "note": "File registered by reference; original file was not copied or modified.",
        }
