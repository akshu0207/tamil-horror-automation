"""Human approval and immutable content locking for screenplay dialogue."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from modules.director.screenplay import Screenplay
from modules.director.tamil_integrity import validate_tamil_dialogue


def _screenplay_digest(screenplay: Screenplay) -> str:
    payload = {
        "screenplay_id": screenplay.screenplay_id,
        "episode_id": screenplay.episode_id,
        "version": screenplay.version,
        "language": screenplay.language,
        "scenes": [
            {
                "number": scene.number,
                "dialogue": [
                    {"character": line.character, "text": line.text, "delivery": line.delivery}
                    for line in scene.dialogue
                ],
            }
            for scene in screenplay.scenes
        ],
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class DialogueApprovalLedger:
    """Track line-level human decisions and invalidate approvals on content changes."""

    SCHEMA_VERSION = 1

    def __init__(self, path: str | Path):
        self.path = Path(path)

    @staticmethod
    def _line_id(scene_number: int, line_number: int) -> str:
        return f"scene-{scene_number:03d}-line-{line_number:03d}"

    def create_review_packet(self, screenplay: Screenplay) -> dict[str, Any]:
        is_tamil = screenplay.language.casefold() in {"ta", "tamil"}
        lines = []
        for scene in screenplay.scenes:
            for index, line in enumerate(scene.dialogue, start=1):
                language_check = validate_tamil_dialogue(line.text) if is_tamil else {
                    "valid": True, "issues": [], "normalized_text": line.text
                }
                lines.append({
                    "line_id": self._line_id(scene.number, index),
                    "scene_number": scene.number,
                    "line_number": index,
                    "character": line.character,
                    "text": line.text,
                    "delivery": line.delivery,
                    "language_check": language_check,
                    "approval": {
                        "status": "pending",
                        "approved_by": None,
                        "approved_at": None,
                        "locked_text_sha256": None,
                    },
                })
        return {
            "schema_version": self.SCHEMA_VERSION,
            "screenplay_id": screenplay.screenplay_id,
            "episode_id": screenplay.episode_id,
            "screenplay_version": screenplay.version,
            "screenplay_sha256": _screenplay_digest(screenplay),
            "language": screenplay.language,
            "status": "pending_review",
            "lines": lines,
        }

    def save_review_packet(self, screenplay: Screenplay) -> Path:
        packet = self.create_review_packet(screenplay)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding="utf-8")
        return self.path

    def _read(self) -> dict[str, Any]:
        try:
            packet = json.loads(self.path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError as exc:
            raise FileNotFoundError(f"Dialogue review packet not found: {self.path}") from exc
        if packet.get("schema_version") != self.SCHEMA_VERSION or not isinstance(packet.get("lines"), list):
            raise ValueError("Unsupported or malformed dialogue approval packet.")
        return packet

    def approve_line(
        self, line_id: str, *, reviewer: str, screenplay: Screenplay
    ) -> dict[str, Any]:
        if not reviewer or not reviewer.strip():
            raise ValueError("A reviewer name is required for dialogue approval.")
        packet = self._read()
        if packet.get("screenplay_sha256") != _screenplay_digest(screenplay):
            raise ValueError("Screenplay changed after review packet creation; regenerate the packet.")
        if packet.get("screenplay_id") != screenplay.screenplay_id:
            raise ValueError("Review packet belongs to a different screenplay.")
        matches = [line for line in packet["lines"] if line.get("line_id") == line_id]
        if len(matches) != 1:
            raise ValueError(f"Unknown or duplicate dialogue line ID: {line_id}")
        line = matches[0]
        if not line["language_check"]["valid"]:
            raise ValueError(f"Dialogue line failed language integrity checks: {line_id}")
        locked_hash = hashlib.sha256(line["text"].encode("utf-8")).hexdigest()
        line["approval"] = {
            "status": "approved",
            "approved_by": reviewer.strip(),
            "approved_at": datetime.now(timezone.utc).isoformat(),
            "locked_text_sha256": locked_hash,
        }
        approved = all(item["approval"]["status"] == "approved" for item in packet["lines"])
        packet["status"] = "approved_and_locked" if approved else "partially_approved"
        self.path.write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding="utf-8")
        return packet

    def approve_all(
        self, *, reviewer: str, screenplay: Screenplay
    ) -> dict[str, Any]:
        """Explicit human action to approve every valid line in the current screenplay."""
        if not reviewer or not reviewer.strip():
            raise ValueError("A reviewer name is required for dialogue approval.")
        packet = self._read()
        if packet.get("screenplay_sha256") != _screenplay_digest(screenplay):
            raise ValueError("Screenplay changed after review packet creation; regenerate the packet.")
        if packet.get("screenplay_id") != screenplay.screenplay_id:
            raise ValueError("Review packet belongs to a different screenplay.")
        invalid = [line["line_id"] for line in packet["lines"] if not line["language_check"]["valid"]]
        if invalid:
            raise ValueError("Cannot approve dialogue with language integrity errors: " + ", ".join(invalid))
        for line in packet["lines"]:
            locked_hash = hashlib.sha256(line["text"].encode("utf-8")).hexdigest()
            line["approval"] = {
                "status": "approved",
                "approved_by": reviewer.strip(),
                "approved_at": datetime.now(timezone.utc).isoformat(),
                "locked_text_sha256": locked_hash,
            }
        packet["status"] = "approved_and_locked"
        self.path.write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding="utf-8")
        return packet

    def verify_locked(self, screenplay: Screenplay) -> bool:
        packet = self._read()
        if packet.get("screenplay_id") != screenplay.screenplay_id:
            return False
        if packet.get("screenplay_sha256") != _screenplay_digest(screenplay):
            return False
        if packet.get("status") != "approved_and_locked" or not packet["lines"]:
            return False
        for line in packet["lines"]:
            if line["approval"]["status"] != "approved":
                return False
            current_hash = hashlib.sha256(line["text"].encode("utf-8")).hexdigest()
            if line["approval"]["locked_text_sha256"] != current_hash:
                return False
        return True
