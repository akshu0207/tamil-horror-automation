"""Fail-closed provenance and usage-rights checks for production media assets.

This gate validates declared provenance metadata. It does not independently verify
licences, authorship, public-domain status, or copyright clearance.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

_ALLOWED_BASES = {"original", "licensed", "public_domain"}


def _required(record: dict[str, Any], field: str, asset: str) -> str:
    value = record.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Asset '{asset}' is missing required rights field '{field}'.")
    return value.strip()


def validate_asset_record(record: dict[str, Any]) -> dict[str, str]:
    """Validate one declared asset and return normalized metadata."""
    if not isinstance(record, dict):
        raise ValueError("Each asset rights entry must be an object.")
    asset_path = _required(record, "path", "unknown")
    basis = _required(record, "rights_basis", asset_path).casefold()
    if basis not in _ALLOWED_BASES:
        raise ValueError(
            f"Asset '{asset_path}' has unsupported rights_basis '{basis}'. "
            "Allowed: original, licensed, public_domain."
        )

    normalized = {
        "path": asset_path,
        "rights_basis": basis,
        "creator": _required(record, "creator", asset_path),
        "media_type": _required(record, "media_type", asset_path),
    }
    if basis == "original":
        normalized["creation_method"] = _required(record, "creation_method", asset_path)
    elif basis == "licensed":
        normalized["license_name"] = _required(record, "license_name", asset_path)
        evidence = record.get("license_url") or record.get("evidence_ref")
        if not isinstance(evidence, str) or not evidence.strip():
            raise ValueError(
                f"Licensed asset '{asset_path}' needs license_url or evidence_ref."
            )
        normalized["license_evidence"] = evidence.strip()
        normalized["attribution"] = str(record.get("attribution", "")).strip()
    else:
        normalized["public_domain_basis"] = _required(
            record, "public_domain_basis", asset_path
        )
        normalized["jurisdiction"] = _required(record, "jurisdiction", asset_path)

    return normalized


def validate_production_assets(
    records: list[dict[str, Any]],
    required_paths: list[Path],
    *,
    base: Path,
) -> list[dict[str, str]]:
    """Require valid rights metadata for every file entering a production render."""
    if not isinstance(records, list):
        raise ValueError("Production blocked: rights metadata missing; manifest must contain an 'assets' list.")

    validated = [validate_asset_record(item) for item in records]
    by_path: dict[str, dict[str, str]] = {}
    for item in validated:
        resolved = str((base / item["path"]).resolve()) if not Path(item["path"]).is_absolute() else str(Path(item["path"]).resolve())
        if resolved in by_path:
            raise ValueError(f"Duplicate asset rights entry for: {item['path']}")
        by_path[resolved] = item

    missing: list[str] = []
    for path in required_paths:
        key = str(path.resolve())
        if key not in by_path:
            missing.append(str(path))
    if missing:
        raise ValueError(
            "Production blocked: rights metadata missing for: " + ", ".join(missing)
        )
    return [by_path[str(path.resolve())] for path in required_paths]
