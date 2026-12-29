from __future__ import annotations

import logging
from datetime import timezone
from zoneinfo import ZoneInfoNotFoundError

import pytest

from app.config import load_settings, load_timezone


_WHISPER_ENV = (
    "WHISPER_MODEL",
    "WHISPER_DEVICE",
    "WHISPER_COMPUTE_TYPE",
    "WHISPER_BEAM_SIZE",
    "WHISPER_CPU_THREADS",
    "PRELOAD_MODELS",
    "STT_ENGINE",
    "TTS_ENGINE",
    "ASSISTANT_NAME",
    "TONY_WEBHOOK_URL",
    "TONY_WEBHOOK_SECRET",
)


def _clear_whisper_env(monkeypatch) -> None:
    for name in _WHISPER_ENV:
        monkeypatch.delenv(name, raising=False)


def test_whisper_defaults_are_low_latency(monkeypatch):
    _clear_whisper_env(monkeypatch)
    settings = load_settings()
    assert settings.whisper_model == "tiny.en"
    assert settings.whisper_device == "cpu"
    assert settings.whisper_compute_type == "int8"
    assert settings.whisper_beam_size == 1
    assert settings.whisper_cpu_threads == 0
    assert settings.preload_models is True


def test_whisper_env_overrides(monkeypatch):
    _clear_whisper_env(monkeypatch)
    monkeypatch.setenv("WHISPER_MODEL", "base.en")
    monkeypatch.setenv("WHISPER_DEVICE", "cuda")
    monkeypatch.setenv("WHISPER_COMPUTE_TYPE", "float16")
    monkeypatch.setenv("WHISPER_BEAM_SIZE", "5")
    monkeypatch.setenv("WHISPER_CPU_THREADS", "16")
    monkeypatch.setenv("PRELOAD_MODELS", "false")
    settings = load_settings()
    assert settings.whisper_model == "base.en"
    assert settings.whisper_device == "cuda"
    assert settings.whisper_compute_type == "float16"
    assert settings.whisper_beam_size == 5
    assert settings.whisper_cpu_threads == 16
    assert settings.preload_models is False


def test_whisper_device_auto_is_accepted(monkeypatch):
    _clear_whisper_env(monkeypatch)
    monkeypatch.setenv("WHISPER_DEVICE", "auto")
    assert load_settings().whisper_device == "auto"


def test_preload_models_truthy_values(monkeypatch):
    _clear_whisper_env(monkeypatch)
    monkeypatch.setenv("PRELOAD_MODELS", "YES")
    assert load_settings().preload_models is True
    monkeypatch.setenv("PRELOAD_MODELS", "off")
    assert load_settings().preload_models is False


def test_invalid_local_timezone_is_rejected(monkeypatch):
    monkeypatch.setenv("LOCAL_TIMEZONE", "Not/AZone")
    with pytest.raises(ValueError, match="LOCAL_TIMEZONE"):
        load_settings()


def test_assistant_name_defaults_to_jarvis(monkeypatch):
    _clear_whisper_env(monkeypatch)
    assert load_settings().assistant_name == "Jarvis"


def test_assistant_name_env_override(monkeypatch):
    _clear_whisper_env(monkeypatch)
    monkeypatch.setenv("ASSISTANT_NAME", "Jarvis")
    assert load_settings().assistant_name == "Jarvis"


def test_webhook_url_and_secret_load_from_env(monkeypatch):
    _clear_whisper_env(monkeypatch)
    monkeypatch.setenv("TONY_WEBHOOK_URL", "https://example.invalid/custom-webhook")
    monkeypatch.setenv("TONY_WEBHOOK_SECRET", "custom-secret")
    settings = load_settings()
    assert settings.tony_webhook_url == "https://example.invalid/custom-webhook"
    assert settings.tony_webhook_secret == "custom-secret"


def test_missing_tzdata_falls_back_to_utc(monkeypatch, caplog):
    def missing(name: str):
        raise ZoneInfoNotFoundError(name)

    monkeypatch.setattr("app.config.ZoneInfo", missing)
    monkeypatch.setenv("LOCAL_TIMEZONE", "Europe/London")
    with caplog.at_level(logging.WARNING, logger="tony.bridge"):
        settings = load_settings()
    assert settings.local_timezone == "UTC"
    assert "fall back to UTC" in caplog.text
    assert load_timezone("Europe/London") is timezone.utc
