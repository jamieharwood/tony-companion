from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.audio import sine_pcm16, wav_bytes_from_pcm16
from app.config import Settings
from app.main import create_app
from app.stt import FakeSTT
from app.tts import FakeTTS


def _settings(**overrides) -> Settings:
    values = dict(
        host="127.0.0.1",
        port=3016,
        tony_webhook_url="https://example.invalid/tony-webhook",
        tony_webhook_secret="test-secret",
        bridge_callback_token="",
        reply_timeout_seconds=3.0,
        stt_engine="fake",
        whisper_model="tiny.en",
        whisper_device="cpu",
        whisper_compute_type="int8",
        whisper_language="en",
        tts_engine="fake",
        piper_voice="en_GB-alan-medium",
        piper_speaker="",
        models_dir=Path("/tmp/tony-models"),
        recent_turns_limit=20,
        whisper_beam_size=1,
        whisper_cpu_threads=0,
        preload_models=True,
    )
    values.update(overrides)
    return Settings(**values)


class SpySTT(FakeSTT):
    name = "faster-whisper"


class SpyTTS(FakeTTS):
    name = "piper"


async def _noop_poster(*_args, **_kwargs):
    return None


def test_startup_skips_preload_for_fake_engines():
    stt = FakeSTT()
    tts = FakeTTS()
    app = create_app(
        settings=_settings(preload_models=True),
        stt=stt,
        tts=tts,
        webhook_poster=_noop_poster,
    )
    with TestClient(app) as client:
        assert client.get("/health").json()["status"] == "ok"
    assert stt.preload_calls == 0
    assert tts.preload_calls == 0


def test_startup_preloads_real_engines_when_enabled():
    stt = SpySTT()
    tts = SpyTTS()
    app = create_app(
        settings=_settings(preload_models=True, stt_engine="faster-whisper", tts_engine="piper"),
        stt=stt,
        tts=tts,
        webhook_poster=_noop_poster,
    )
    with TestClient(app) as client:
        payload = client.get("/health").json()
        assert payload["preload_models"] is True
        assert payload["whisper_model"] == "tiny.en"
    assert stt.preload_calls == 1
    assert tts.preload_calls == 1


def test_startup_respects_preload_models_false():
    stt = SpySTT()
    tts = SpyTTS()
    app = create_app(
        settings=_settings(preload_models=False),
        stt=stt,
        tts=tts,
        webhook_poster=_noop_poster,
    )
    with TestClient(app):
        pass
    assert stt.preload_calls == 0
    assert tts.preload_calls == 0


def _complete_pending(client, reply="Lamp is on.", mood="happy", timeout=2.5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        turns = client.get("/api/turns").json()["turns"]
        waiting = [turn for turn in turns if turn["status"] == "waiting"]
        if waiting:
            return client.post(
                "/api/reply",
                json={"request_id": waiting[0]["request_id"], "reply": reply, "mood": mood},
            )
        time.sleep(0.02)
    raise AssertionError("No pending turn appeared")


def test_turn_logs_stt_and_tts_timing(caplog):
    async def poster(*_args, **_kwargs):
        return None

    app = create_app(
        settings=_settings(),
        stt=FakeSTT("Turn on the desk lamp."),
        tts=FakeTTS(),
        webhook_poster=poster,
    )
    with TestClient(app) as client:
        worker = threading.Thread(target=_complete_pending, args=(client,))
        worker.start()
        wav = wav_bytes_from_pcm16(sine_pcm16(0.3), 16000)
        with caplog.at_level(logging.INFO, logger="tony.bridge"):
            response = client.post("/api/utterance", content=wav, headers={"Content-Type": "audio/wav"})
        worker.join(timeout=3)
    assert response.status_code == 200
    body = response.json()
    assert "stt_ms" in body
    assert "tts_ms" in body
    assert any("stt_ms=" in record.getMessage() and "tts_ms=" in record.getMessage() for record in caplog.records)
