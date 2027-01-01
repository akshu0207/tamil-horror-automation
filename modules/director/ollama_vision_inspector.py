"""Optional local Ollama vision review for character and shot consistency.

No hosted API is used. The reviewer is disabled unless explicitly enabled by
the caller and talks only to a locally running Ollama server.
"""
from __future__ import annotations

import base64
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

from PIL import Image


@dataclass(frozen=True)
class SemanticFinding:
    image_path: str
    status: str
    identity_match: str
    single_braid_visible: str
    style_match: str
    confidence: float | None
    issues: tuple[str, ...]
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SemanticInspectionReport:
    status: str
    provider: str
    model: str
    checked_count: int
    flagged_count: int
    findings: tuple[SemanticFinding, ...]
    note: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status, "provider": self.provider, "model": self.model,
            "checked_count": self.checked_count, "flagged_count": self.flagged_count,
            "findings": [finding.to_dict() for finding in self.findings],
            "note": self.note,
        }


class OllamaVisionInspector:
    """Review rendered frames with a locally installed multimodal Ollama model."""

    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        timeout: int = 180,
        max_image_bytes: int = 8_000_000,
    ) -> None:
        self.model = model or os.getenv("OLLAMA_VISION_MODEL", "llava:7b")
        self.base_url = (base_url or os.getenv(
            "OLLAMA_BASE_URL", "http://127.0.0.1:11434"
        )).rstrip("/")
        self.timeout = timeout
        self.max_image_bytes = max_image_bytes

    @staticmethod
    def _encode_image(path: Path, max_bytes: int) -> str:
        with Image.open(path) as source:
            image = source.convert("RGB")
            image.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
            from io import BytesIO
            buffer = BytesIO()
            image.save(buffer, format="JPEG", quality=88, optimize=True)
            payload = buffer.getvalue()
        if len(payload) > max_bytes:
            raise ValueError(
                f"Image remains larger than the configured {max_bytes}-byte limit: {path}"
            )
        return base64.b64encode(payload).decode("ascii")

    def inspect_image(
        self,
        image_path: str | Path,
        *,
        expected_identity: str,
        expected_style: str = "cinematic 3D anime horror, realistic young-adult proportions",
        reference_image: str | Path | None = None,
    ) -> SemanticFinding:
        path = Path(image_path)
        if not path.is_file():
            raise FileNotFoundError(path)
        images = [self._encode_image(path, self.max_image_bytes)]
        if reference_image is not None:
            reference = Path(reference_image)
            if reference.is_file():
                images.append(self._encode_image(reference, self.max_image_bytes))
        prompt = (
            "You are a conservative visual continuity inspector. Inspect the FIRST image "
            "as the candidate. If a SECOND image is supplied, use it only as the visual "
            "identity reference. Do not infer unseen details. If hair is obscured or the "
            "image is too ambiguous, use 'uncertain'. Return JSON only with exactly these "
            "keys: identity_match (yes/no/uncertain), single_braid_visible "
            "(yes/no/uncertain/not_applicable), style_match (yes/no/uncertain), "
            "confidence (number 0..1), issues (array of short strings), explanation "
            "(short string). For Aathirai, identity includes her face and exactly ONE "
            "single long black braid, never twin braids or multiple plaits. "
            f"Expected character canon: {expected_identity}. "
            f"Expected visual style: {expected_style}. "
            "Flag clear contradictions, not merely missing camera visibility."
        )
        payload = {
            "model": self.model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0},
            "messages": [{"role": "user", "content": prompt, "images": images}],
        }
        request = Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except (URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Local Ollama vision review failed: {exc}") from exc
        content = result.get("message", {}).get("content")
        if not isinstance(content, str):
            raise RuntimeError("Ollama vision model returned no message content.")
        try:
            data = json.loads(content)
            identity = str(data["identity_match"]).lower()
            braid = str(data["single_braid_visible"]).lower()
            style = str(data["style_match"]).lower()
            confidence = float(data["confidence"])
            issues = tuple(str(item) for item in data.get("issues", []))
            explanation = str(data.get("explanation", ""))
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError("Ollama vision response did not match the review schema.") from exc
        if identity not in {"yes", "no", "uncertain"}:
            raise RuntimeError("Invalid identity_match value from vision model.")
        if braid not in {"yes", "no", "uncertain", "not_applicable"}:
            raise RuntimeError("Invalid single_braid_visible value from vision model.")
        if style not in {"yes", "no", "uncertain"} or not 0 <= confidence <= 1:
            raise RuntimeError("Invalid style_match or confidence value from vision model.")
        # A model's 'uncertain' is never promoted to a pass.
        passed = identity == "yes" and style == "yes" and braid in {"yes", "not_applicable"}
        return SemanticFinding(
            image_path=str(path),
            status="passed" if passed else "review_required",
            identity_match=identity,
            single_braid_visible=braid,
            style_match=style,
            confidence=confidence,
            issues=issues,
            explanation=explanation,
        )

    def inspect_directory(
        self,
        directory: str | Path,
        *,
        expected_identity: str,
        reference_image: str | Path | None = None,
        limit: int = 30,
    ) -> SemanticInspectionReport:
        root = Path(directory)
        candidates = [
            path for path in sorted(root.rglob("*"))
            if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
            and not {"character-references", "benchmark-frames"}.intersection(path.parts)
        ][:limit]
        findings: list[SemanticFinding] = []
        for path in candidates:
            try:
                findings.append(self.inspect_image(
                    path, expected_identity=expected_identity,
                    reference_image=reference_image,
                ))
            except (OSError, ValueError, RuntimeError) as exc:
                findings.append(SemanticFinding(
                    image_path=str(path), status="review_required",
                    identity_match="uncertain", single_braid_visible="uncertain",
                    style_match="uncertain", confidence=None,
                    issues=("vision_inspection_failed",), explanation=str(exc),
                ))
        flagged = sum(item.status != "passed" for item in findings)
        return SemanticInspectionReport(
            status="no_images_to_check" if not findings else (
                "review_required" if flagged else "semantic_checks_passed"
            ),
            provider="ollama_local",
            model=self.model,
            checked_count=len(findings),
            flagged_count=flagged,
            findings=tuple(findings),
            note=(
                "Vision-model judgments are fallible; uncertain results require final creator review. "
                "No network request leaves the configured local Ollama host."
            ),
        )
