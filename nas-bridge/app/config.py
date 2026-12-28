"""Environment-driven configuration for the NAS voice bridge."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _env(name: str, default: str = "") -> str:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip()


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    if not raw:
        return default
    return int(raw)


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    tony_webhook_url: str
    tony_webhook_secret: str
    bridge_callback_token: str
    reply_timeout_seconds: float
    stt_engine: str
    whisper_model: str
    whisper_device: str
    whisper_compute_type: str
    whisper_language: str
    tts_engine: str
    piper_voice: str
    piper_speaker: str
    models_dir: Path
    recent_turns_limit: int

    @property
    def callback_auth_required(self) -> bool:
        return bool(self.bridge_callback_token)


def load_settings() -> Settings:
    models_dir = Path(_env("MODELS_DIR", "/app/models"))
    return Settings(
        host=_env("HOST", "0.0.0.0"),
        port=_env_int("PORT", 3016),
        tony_webhook_url=_env("TONY_WEBHOOK_URL"),
        tony_webhook_secret=_env("TONY_WEBHOOK_SECRET"),
        bridge_callback_token=_env("BRIDGE_CALLBACK_TOKEN"),
        reply_timeout_seconds=float(_env("REPLY_TIMEOUT_SECONDS", "90") or "90"),
        stt_engine=_env("STT_ENGINE", "faster-whisper").lower(),
        whisper_model=_env("WHISPER_MODEL", "base.en"),
        whisper_device=_env("WHISPER_DEVICE", "cpu"),
        whisper_compute_type=_env("WHISPER_COMPUTE_TYPE", "int8"),
        whisper_language=_env("WHISPER_LANGUAGE", "en"),
        tts_engine=_env("TTS_ENGINE", "piper").lower(),
        piper_voice=_env("PIPER_VOICE", "en_GB-alan-medium"),
        piper_speaker=_env("PIPER_SPEAKER"),
        models_dir=models_dir,
        recent_turns_limit=_env_int("RECENT_TURNS_LIMIT", 40),
    )
