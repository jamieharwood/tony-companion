from __future__ import annotations

from app.config import load_settings


_WHISPER_ENV = (
    "WHISPER_MODEL",
    "WHISPER_DEVICE",
    "WHISPER_COMPUTE_TYPE",
    "WHISPER_BEAM_SIZE",
    "WHISPER_CPU_THREADS",
    "PRELOAD_MODELS",
    "STT_ENGINE",
    "TTS_ENGINE",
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
