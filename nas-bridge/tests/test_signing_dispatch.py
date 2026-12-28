import hashlib
import hmac
from pathlib import Path

import httpx
import pytest

from app.config import Settings
from app.webhook import encode_payload, post_tony_webhook, build_webhook_payload


def make_settings() -> Settings:
    return Settings(
        host="127.0.0.1",
        port=3016,
        tony_webhook_url="https://example.invalid/tony-webhook",
        tony_webhook_secret="test-secret",
        bridge_callback_token="",
        reply_timeout_seconds=3.0,
        stt_engine="fake",
        whisper_model="base.en",
        whisper_device="cpu",
        whisper_compute_type="int8",
        whisper_language="en",
        tts_engine="fake",
        piper_voice="en_GB-alan-medium",
        piper_speaker="",
        models_dir=Path("/tmp/tony-models"),
        recent_turns_limit=20,
    )


@pytest.mark.asyncio
async def test_post_tony_webhook_sets_bearer_and_hub_signature():
    settings = make_settings()
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["headers"] = request.headers
        captured["body"] = request.content
        return httpx.Response(200, json={"ok": True})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        response = await post_tony_webhook(settings, "req-1", "hello tony", client=client)

    assert response is not None and response.status_code == 200
    body = captured["body"]
    expected = hmac.new(settings.tony_webhook_secret.encode(), body, hashlib.sha256).hexdigest()
    assert captured["headers"]["Authorization"] == f"Bearer {settings.tony_webhook_secret}"
    assert captured["headers"]["X-Hub-Signature-256"] == f"sha256={expected}"
    payload = build_webhook_payload("req-1", "hello tony")
    # Body is compact JSON with the required fields.
    assert b"req-1" in body
    assert encode_payload(payload)
