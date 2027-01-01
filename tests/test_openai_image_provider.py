import base64
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from modules.director.image_provider import ImageGenerationRequest
from modules.director.openai_image_provider import OpenAIImageProvider


PNG = b"\x89PNG\r\n\x1a\n" + b"test-png"
PNG_B64 = base64.b64encode(PNG).decode("ascii")


def make_request(tmp_path, *, references=()):
    return ImageGenerationRequest(
        asset_id="scene-001",
        prompt="Cinematic Tamil village street at night.",
        negative_prompt="text, watermark",
        output_path=tmp_path / "images" / "scene-001.png",
        aspect_ratio="9:16",
        reference_images=tuple(references),
    )


def fake_response(payload):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(payload).encode("utf-8")
    return Response()


def test_paid_usage_is_disabled_by_default_and_sends_no_request(tmp_path):
    provider = OpenAIImageProvider(api_key="secret-test-key", allow_paid_usage=False)
    with patch("modules.director.openai_image_provider.urlopen") as mocked:
        with pytest.raises(RuntimeError, match="Paid image generation is disabled"):
            provider.generate(make_request(tmp_path))
    mocked.assert_not_called()


def test_generation_uses_json_endpoint_and_writes_png(tmp_path):
    provider = OpenAIImageProvider(
        api_key="secret-test-key", allow_paid_usage=True,
    )
    with patch(
        "modules.director.openai_image_provider.urlopen",
        return_value=fake_response({"data": [{"b64_json": PNG_B64}]}),
    ) as mocked:
        result = provider.generate(make_request(tmp_path))

    sent = mocked.call_args.args[0]
    assert sent.full_url.endswith("/v1/images/generations")
    assert sent.get_header("Content-type") == "application/json"
    body = json.loads(sent.data.decode("utf-8"))
    assert body["model"] == "gpt-image-2.6-flare"
    assert body["n"] == 1
    assert body["size"] == "1024x1536"
    assert result.success
    assert result.output_path.read_bytes() == PNG


def test_reference_image_uses_edits_endpoint_and_multipart(tmp_path):
    reference = tmp_path / "aathirai.png"
    reference.write_bytes(PNG)
    provider = OpenAIImageProvider(api_key="secret", allow_paid_usage=True)
    with patch(
        "modules.director.openai_image_provider.urlopen",
        return_value=fake_response({"data": [{"b64_json": PNG_B64}]}),
    ) as mocked:
        result = provider.generate(make_request(tmp_path, references=(reference,)))

    sent = mocked.call_args.args[0]
    assert sent.full_url.endswith("/v1/images/edits")
    assert sent.get_header("Content-type").startswith("multipart/form-data; boundary=")
    assert b'name="image[]"; filename="aathirai.png"' in sent.data
    assert result.success


def test_missing_api_key_fails_before_network_call(tmp_path):
    provider = OpenAIImageProvider(api_key="", allow_paid_usage=True)
    with patch("modules.director.openai_image_provider.urlopen") as mocked:
        with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
            provider.generate(make_request(tmp_path))
    mocked.assert_not_called()


def test_reference_count_limit_fails_before_network_call(tmp_path):
    references = []
    for index in range(2):
        path = tmp_path / f"ref-{index}.png"
        path.write_bytes(PNG)
        references.append(path)
    provider = OpenAIImageProvider(
        api_key="secret", allow_paid_usage=True, max_reference_images=1,
    )
    with patch("modules.director.openai_image_provider.urlopen") as mocked:
        with pytest.raises(ValueError, match="reference images"):
            provider.generate(make_request(tmp_path, references=references))
    mocked.assert_not_called()


def test_invalid_image_payload_is_rejected(tmp_path):
    provider = OpenAIImageProvider(api_key="secret", allow_paid_usage=True)
    with patch(
        "modules.director.openai_image_provider.urlopen",
        return_value=fake_response({"data": [{"b64_json": "not-base64!"}]}),
    ):
        with pytest.raises(RuntimeError, match="invalid base64"):
            provider.generate(make_request(tmp_path))

def test_process_request_cap_blocks_extra_paid_requests(tmp_path):
    provider = OpenAIImageProvider(
        api_key="secret", allow_paid_usage=True, max_requests_per_process=1,
    )
    with patch(
        "modules.director.openai_image_provider.urlopen",
        return_value=fake_response({"data": [{"b64_json": PNG_B64}]}),
    ) as mocked:
        provider.generate(make_request(tmp_path))
        with pytest.raises(RuntimeError, match="request limit reached"):
            provider.generate(make_request(tmp_path / "second"))

    assert mocked.call_count == 1
