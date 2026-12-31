"""Local asset registry, reuse lookup, and fail-closed blueprint readiness audit."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from modules.director.production_blueprint import ProductionBlueprint
from modules.director.rights_gate import validate_asset_record


class AssetProductionManager:
    """Track supplied media and declared rights locally; never generates assets."""

    def __init__(self, database_path: str | Path = "data/director_assets.sqlite3") -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS assets (
                    asset_key TEXT PRIMARY KEY,
                    asset_type TEXT NOT NULL,
                    path TEXT NOT NULL,
                    rights_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT ''
                )
            """)
            connection.execute("CREATE INDEX IF NOT EXISTS idx_assets_type ON assets(asset_type)")

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def register(
        self, asset_key: str, asset_type: str, path: str | Path,
        rights_record: dict[str, Any], *, notes: str = "", status: str = "available",
    ) -> None:
        """Register an asset only after its declared rights metadata is structurally valid."""
        if not asset_key.strip() or not asset_type.strip():
            raise ValueError("Asset key and type are required.")
        if status not in {"available", "placeholder", "pending_review", "rejected"}:
            raise ValueError("Unsupported asset review status.")
        normalized = validate_asset_record(rights_record)
        if Path(normalized["path"]) != Path(path):
            raise ValueError("Rights record path must match the registered asset path.")
        if not Path(path).expanduser().is_file():
            raise FileNotFoundError(f"Asset file not found: {path}")
        with self._connect() as connection:
            connection.execute("""
                INSERT INTO assets (asset_key, asset_type, path, rights_json, status, notes)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(asset_key) DO UPDATE SET
                    asset_type=excluded.asset_type, path=excluded.path,
                    rights_json=excluded.rights_json, status=excluded.status, notes=excluded.notes
            """, (asset_key, asset_type, str(path), json.dumps(normalized), status, notes))

    def submit_for_review(self, asset_key: str, notes: str = "") -> None:
        """Move a generated placeholder/artwork into the explicit human-review queue."""
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE assets SET status='pending_review', notes=? WHERE asset_key=? AND status IN ('placeholder','pending_review')",
                (notes.strip() or "Awaiting human visual and rights review.", asset_key),
            )
            if cursor.rowcount == 0:
                raise KeyError(f"Unknown or ineligible asset key: {asset_key}")

    def approve(self, asset_key: str, *, reviewer: str, notes: str = "") -> None:
        """Approve a reviewed asset for production use; reviewer identity is required."""
        if not reviewer.strip():
            raise ValueError("A reviewer identity is required for asset approval.")
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE assets SET status='available', notes=? WHERE asset_key=? AND status='pending_review'",
                (f"Approved by {reviewer.strip()}. {notes.strip()}".strip(), asset_key),
            )
            if cursor.rowcount == 0:
                raise KeyError(f"Asset must exist and be pending review: {asset_key}")

    def reject(self, asset_key: str, reason: str) -> None:
        if not reason.strip():
            raise ValueError("A rejection reason is required.")
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE assets SET status='rejected', notes=? WHERE asset_key=?",
                (reason.strip(), asset_key),
            )
            if cursor.rowcount == 0:
                raise KeyError(f"Unknown asset key: {asset_key}")

    def get(self, asset_key: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM assets WHERE asset_key=?", (asset_key,)).fetchone()
        if row is None:
            return None
        return {
            "asset_key": row["asset_key"], "asset_type": row["asset_type"],
            "path": row["path"], "rights": json.loads(row["rights_json"]),
            "status": row["status"], "notes": row["notes"],
        }

    def find_reusable(self, asset_type: str) -> list[dict[str, Any]]:
        """Return available assets of a compatible type; caller must still check context."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT asset_key FROM assets WHERE asset_type=? AND status='available' ORDER BY asset_key",
                (asset_type,),
            ).fetchall()
        return [self.get(row["asset_key"]) for row in rows]

    def audit(self, blueprint: ProductionBlueprint, *, base: str | Path = ".") -> dict[str, Any]:
        """Report missing, rejected, and invalid assets without silently clearing anything."""
        root = Path(base)
        missing: list[str] = []
        rejected: list[str] = []
        invalid: list[str] = []
        ready: list[str] = []
        not_approved: list[str] = []
        for requirement in blueprint.asset_requirements:
            if not requirement.required:
                continue
            item = self.get(requirement.asset_key)
            if item is None or item["status"] == "missing":
                missing.append(requirement.asset_key)
                continue
            if item["status"] == "rejected":
                rejected.append(requirement.asset_key)
                continue
            if item["status"] != "available":
                not_approved.append(requirement.asset_key)
                continue
            if item["asset_type"] != requirement.asset_type:
                invalid.append(requirement.asset_key)
                continue
            path = Path(item["path"]).expanduser()
            resolved = path if path.is_absolute() else root / path
            if not resolved.is_file():
                missing.append(requirement.asset_key)
                continue
            try:
                validate_asset_record(item["rights"])
            except (TypeError, ValueError):
                invalid.append(requirement.asset_key)
                continue
            ready.append(requirement.asset_key)
        return {
            "blueprint_id": blueprint.blueprint_id,
            "ready": not missing and not rejected and not not_approved and not invalid,
            "required_count": sum(item.required for item in blueprint.asset_requirements),
            "ready_count": len(ready),
            "missing": missing,
            "rejected": rejected,
            "not_approved": not_approved,
            "invalid_rights": invalid,
            "ready_asset_keys": ready,
            "limitations": [
                "Rights checks validate declared metadata, not actual ownership or licence terms.",
                "Generated placeholders and pending-review artwork never count as production-ready.",
                "Reusable assets still require human/context review for character, world, and scene consistency.",
            ],
        }
