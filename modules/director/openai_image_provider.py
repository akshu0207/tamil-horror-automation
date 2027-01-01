"""Paid-gated OpenAI GPT Image adapter.

No request is sent unless OPENAI_IMAGE_ALLOW_PAID_USAGE=true. One API request
produces one image; this adapter never retries or silently falls back.
"""
from __future__ import annotations

import base64
import json
import os
import uuid
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from modules.director.image_provider import (
    ImageGenerationRequest,
    ImageGenerationResult,
)


class OpenAIImageProvider:
    """Generate one PNG using OpenAI's Images API, optionally with references."""

    provider_id = "openai-image"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        allow_paid_usage: bool | None = None,
        timeout_seconds: int = 180,
        max_reference_images: int = 4,
        max_requests_per_process: int | None = None,
        image_size: str = "1024x1536",
    ) -> None:
        self.api_key = api_key if api_key is not None else os.getenv("OPENAI_API_KEY", "")
        self.model = model or os.getenv("OPENAI_IMAGE_MODEL", "gpt-image-2.6-flare")
        self.allow_paid_usage = (
            allow_paid_usage if allow_paid_usage is not None
            else os.getenv("OPENAI_IMAGE_ALLOW_PAID_USAGE", "").lower() == "true"
        )
        self.timeout_seconds = timeout_seconds
        self.max_reference_images = max_reference_images
        self.max_requests_per_process = (
            max_requests_per_process if max_requests_per_process is not None
            else int(os.getenv("OPENAI_IMAGE_MAX_REQUESTS_PER_RUN", "3"))
        )
        self._requests_sent = 0
        self.image_size = image_size
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero.")
        if self.max_reference_images < 0:
            raise ValueError("max_reference_images cannot be negative.")
        if self.max_requests_per_process <= 0:
            raise ValueError("max_requests_per_process must be greater than zero.")
        if self.image_size not in {"1024x1536", "1536x1024", "1024x1024"}:
            raise ValueError("Unsupported image_size. Use a supported portrait, landscape, or square size.")

    @staticmethod
    def _multipart(fields: dict[str, str], images: tuple[Path, ...]) -> tuple[bytes, str]:
        boundary = "----OpsMindImage" + uuid.uuid4().hex
        chunks: list[bytes] = []
        for name, value in fields.items():
            chunks.extend([
                f"--{boundary}\r\n".encode(),
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode(),
                value.encode("utf-8"),
                b"\r\n",
            ])
        for path in images:
            mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
            chunks.extend([
                f"--{boundary}\r\n".encode(),
                f'Content-Disposition: form-data; name="image[]"; filename="{path.name}"\r\n'.encode(),
                f"Content-Type: {mime}\r\n\r\n".encode(),
                path.read_bytes(),
                b"\r\n",
            ])
        chunks.append(f"--{boundary}--\r\n".encode())
        return b"".join(chunks), f"multipart/form-data; boundary={boundary}"

    def _post(self, request: Request) -> dict[str, Any]:
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                payload = response.read()
        except HTTPError as exc:
            # Avoid returning request headers or any secret-bearing data.
            detail = exc.read(2048).decode("utf-8", errors="replace")
            raise RuntimeError(f"OpenAI image API returned HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError) as exc:
            raise RuntimeError(f"OpenAI image API request failed: {exc}") from exc
        try:
            data = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RuntimeError("OpenAI image API returned an invalid JSON response.") from exc
        if not isinstance(data, dict):
            raise RuntimeError("OpenAI image API response must be a JSON object.")
        return data

    def generate(self, request: ImageGenerationRequest) -> ImageGenerationResult:
        if not self.allow_paid_usage:
            raise RuntimeError(
                "Paid image generation is disabled. Set OPENAI_IMAGE_ALLOW_PAID_USAGE=true "
                "only after explicitly approving image API spend."
            )
        if not self.api_key.strip():
            raise RuntimeError("OPENAI_API_KEY is not configured.")
        if self._requests_sent >= self.max_requests_per_process:
            raise RuntimeError(
                "OpenAI image request limit reached for this process "
                f"({self.max_requests_per_process}). Raise OPENAI_IMAGE_MAX_REQUESTS_PER_RUN "
                "only after reviewing the image-generation budget."
            )
        if len(request.reference_images) > self.max_reference_images:
            raise ValueError(
                f"Request has {len(request.reference_images)} reference images; "
                f"limit is {self.max_reference_images}."
            )
        for path in request.reference_images:
            if not path.is_file():
                raise FileNotFoundError(f"Reference image does not exist: {path}")
            if path.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
                raise ValueError(f"Unsupported reference image format: {path.suffix}")

        prompt = request.prompt
        if request.negative_prompt.strip():
            prompt += "\nAvoid: " + request.negative_prompt.strip()
        fields = {
            "model": self.model,
            "prompt": prompt,
            "size": self.image_size,
            "quality": "high",
            "output_format": "png",
            "n": "1",
        }
        if request.reference_images:
            body, content_type = self._multipart(fields, request.reference_images)
            endpoint = "https://api.openai.com/v1/images/edits"
        else:
            json_fields = {**fields, "n": 1}
            body = json.dumps(json_fields).encode("utf-8")
            content_type = "application/json"
            endpoint = "https://api.openai.com/v1/images/generations"

        http_request = Request(
            endpoint,
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": content_type,
            },
            method="POST",
        )
        # Count before the network call: a timeout may still have been billed upstream.
        self._requests_sent += 1
        response = self._post(http_request)
        items = response.get("data")
        if not isinstance(items, list) or not items or not isinstance(items[0], dict):
            raise RuntimeError("OpenAI image API response did not contain an image.")
        encoded = items[0].get("b64_json")
        if not isinstance(encoded, str) or not encoded:
            raise RuntimeError("OpenAI image API response did not contain base64 image data.")
        try:
            image_bytes = base64.b64decode(encoded, validate=True)
        except (ValueError, base64.binascii.Error) as exc:
            raise RuntimeError("OpenAI image API returned invalid base64 image data.") from exc
        if not image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            raise RuntimeError("OpenAI image API output was not a PNG.")
        request.output_path.parent.mkdir(parents=True, exist_ok=True)
        request.output_path.write_bytes(image_bytes)
        usage = response.get("usage")
        metadata = {"model": self.model, "size": self.image_size}
        if isinstance(usage, dict):
            metadata["usage"] = json.dumps(usage, sort_keys=True)
        return ImageGenerationResult(
            provider=self.provider_id,
            status="completed",
            output_path=request.output_path,
            provider_job_id=None,
            message="OpenAI image generated; portrait source may require a final 9:16 crop.",
            metadata=metadata,
        )
