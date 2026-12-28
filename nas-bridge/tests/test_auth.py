from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.stt import FakeSTT
from app.tts import FakeTTS


def _settings() -> Settings:
    return Settings(
        host="127.0.0.1",
        port=3016,
        tony_webhook_url="https://example.invalid/tony-webhook",
        tony_webhook_secret="test-secret",
        bridge_callback_token="callback-secret",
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


def test_callback_token_required_when_configured():
    app = create_app(
        settings=_settings(),
        stt=FakeSTT(),
        tts=FakeTTS(),
        webhook_poster=lambda *args, **kwargs: None,
    )
    with TestClient(app) as client:
        denied = client.post(
            "/api/reply",
            json={"request_id": "broadcast", "reply": "Hi", "mood": "neutral"},
        )
        assert denied.status_code == 401
        allowed = client.post(
            "/api/reply",
            json={"request_id": "broadcast", "reply": "Hi", "mood": "neutral"},
            headers={"Authorization": "Bearer callback-secret"},
        )
        assert allowed.status_code == 200
