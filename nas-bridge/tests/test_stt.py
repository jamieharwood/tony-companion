from __future__ import annotations

import sys
import types
from pathlib import Path

import numpy as np

from app.stt import FasterWhisperSTT
from app.config import Settings


def _settings(**overrides) -> Settings:
    values = dict(
        host="127.0.0.1",
        port=3016,
        tony_webhook_url="https://example.invalid/tony-webhook",
        tony_webhook_secret="test-secret",
        bridge_callback_token="",
        reply_timeout_seconds=3.0,
        stt_engine="faster-whisper",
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
        whisper_cpu_threads=16,
        preload_models=True,
    )
    values.update(overrides)
    return Settings(**values)


class _FakeWhisperModel:
    last_init: dict | None = None
    last_transcribe: dict | None = None

    def __init__(self, model, **kwargs):
        type(self).last_init = {"model": model, **kwargs}
        self.model = model
        self.kwargs = kwargs

    def transcribe(self, audio, **kwargs):
        type(self).last_transcribe = {"audio_size": int(getattr(audio, "size", 0)), **kwargs}
        segment = types.SimpleNamespace(text=" hello ")
        return [segment], types.SimpleNamespace(language="en")


def _install_fake_whisper(monkeypatch) -> None:
    fake_module = types.ModuleType("faster_whisper")
    fake_module.WhisperModel = _FakeWhisperModel
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_module)
    _FakeWhisperModel.last_init = None
    _FakeWhisperModel.last_transcribe = None


def test_faster_whisper_passes_cpu_threads_and_greedy_beam(monkeypatch, tmp_path):
    _install_fake_whisper(monkeypatch)
    engine = FasterWhisperSTT(_settings(models_dir=tmp_path, whisper_cpu_threads=16, whisper_beam_size=1))
    pcm = (np.zeros(1600, dtype=np.int16)).tobytes()
    text = engine.transcribe(pcm, 16000)
    assert text == "hello"
    assert _FakeWhisperModel.last_init is not None
    assert _FakeWhisperModel.last_init["model"] == "tiny.en"
    assert _FakeWhisperModel.last_init["device"] == "cpu"
    assert _FakeWhisperModel.last_init["compute_type"] == "int8"
    assert _FakeWhisperModel.last_init["cpu_threads"] == 16
    assert _FakeWhisperModel.last_transcribe is not None
    assert _FakeWhisperModel.last_transcribe["beam_size"] == 1
    assert _FakeWhisperModel.last_transcribe["vad_filter"] is True


def test_faster_whisper_preload_warms_model(monkeypatch, tmp_path):
    _install_fake_whisper(monkeypatch)
    engine = FasterWhisperSTT(_settings(models_dir=tmp_path))
    engine.preload()
    assert engine._model is not None
    assert _FakeWhisperModel.last_transcribe is not None
    assert _FakeWhisperModel.last_transcribe["beam_size"] == 1
    assert _FakeWhisperModel.last_transcribe["vad_filter"] is False
