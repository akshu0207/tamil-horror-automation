"""Read-only Google Flow credit status via the unofficial gflow-cli.

This module never starts a generation. The CLI is third-party browser automation,
not a Google-supported API. Unknown output is treated as unavailable, never zero.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class FlowCreditStatus:
    status: str
    profile: str
    available_credits: int | None
    checked_at: str
    message: str
    source: str = "gflow-cli (unofficial third-party browser automation)"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _credits_from_json(value: Any) -> int | None:
    if isinstance(value, dict):
        for key in ("available_credits", "availableCredits", "balance", "credits_remaining"):
            candidate = value.get(key)
            if isinstance(candidate, int) and not isinstance(candidate, bool) and candidate >= 0:
                return candidate
        for child in value.values():
            found = _credits_from_json(child)
            if found is not None:
                return found
    elif isinstance(value, list):
        for child in value:
            found = _credits_from_json(child)
            if found is not None:
                return found
    return None


def parse_credit_balance(output: str) -> int | None:
    """Parse only explicit balance labels; ambiguous CLI output stays unknown."""
    text = output.strip()
    if not text:
        return None
    try:
        parsed = _credits_from_json(json.loads(text))
        if parsed is not None:
            return parsed
    except (json.JSONDecodeError, TypeError):
        pass
    patterns = (
        r"(?im)^\s*(?:available\s+credits|credits\s+available|credit\s+balance|remaining\s+credits)\s*[:=]\s*(\d+)\b",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return int(match.group(1))
    return None


def read_live_credit_status(profile: str = "flow-test", *, timeout: int = 45) -> FlowCreditStatus:
    """Read the current account balance without generating or spending credits."""
    checked_at = datetime.now(timezone.utc).isoformat()
    executable = shutil.which("gflow")
    if not executable:
        return FlowCreditStatus("unavailable", profile, None, checked_at,
                                "gflow CLI was not found in this environment.")
    try:
        result = subprocess.run(
            [executable, "credits", "user", "--profile", profile],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired:
        return FlowCreditStatus("unavailable", profile, None, checked_at,
                                "Flow credit check timed out; no generation was started.")
    except OSError as exc:
        return FlowCreditStatus("unavailable", profile, None, checked_at,
                                f"Could not start gflow CLI: {exc}")
    combined = "\n".join(part for part in (result.stdout, result.stderr) if part).strip()
    if result.returncode != 0:
        return FlowCreditStatus("auth_or_cli_error", profile, None, checked_at,
                                combined[-1200:] or f"gflow exited with code {result.returncode}.")
    balance = parse_credit_balance(result.stdout)
    if balance is None:
        return FlowCreditStatus("unavailable", profile, None, checked_at,
                                "gflow returned successfully, but its balance format was not recognised. "
                                "No balance is assumed and no generation may proceed.")
    return FlowCreditStatus("available", profile, balance, checked_at,
                            "Live balance read successfully; this check did not spend credits.")
