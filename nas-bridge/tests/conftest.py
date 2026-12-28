from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.stt import FakeSTT
from app.tts import FakeTTS


def make_settings(**overrides) -> Settings:
    values = dict(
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
    values.update(overrides)
    return Settings(**values)


@pytest.fixture
def captured_webhooks():
    return []


@pytest.fixture
def app(captured_webhooks):
    os.environ["STT_ENGINE"] = "fake"
    os.environ["TTS_ENGINE"] = "fake"

    async def poster(settings, request_id, transcript, client=None):
        captured_webhooks.append(
            {
                "request_id": request_id,
                "transcript": transcript,
                "url": settings.tony_webhook_url,
                "secret": settings.tony_webhook_secret,
            }
        )
        return None

    return create_app(
        settings=make_settings(),
        stt=FakeSTT("Turn on the desk lamp."),
        tts=FakeTTS(),
        webhook_poster=poster,
    )


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client
