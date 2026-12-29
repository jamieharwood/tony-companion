"""Environment-driven configuration for the NAS voice bridge."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import tzinfo, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

logger = logging.getLogger("tony.bridge")

_TRUE_VALUES = {"1", "true", "yes", "on"}
_FALSE_VALUES = {"0", "false", "no", "off"}
_WHISPER_DEVICES = {"cpu", "cuda", "auto"}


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


def _env_bool(name: str, default: bool) -> bool:
    raw = _env(name).lower()
    if not raw:
        return default
    if raw in _TRUE_VALUES:
        return True
    if raw in _FALSE_VALUES:
        return False
    raise ValueError(f"{name} must be a boolean (true/false), got {raw!r}")


def timezone_database_available() -> bool:
    try:
        ZoneInfo("UTC")
    except ZoneInfoNotFoundError:
        return False
    return True


def load_timezone(name: str) -> tzinfo:
    """Return tzinfo for an IANA name, falling back to Europe/London then UTC."""
    requested = (name or "").strip() or "Europe/London"
    for candidate in (requested, "Europe/London", "UTC"):
        try:
            return ZoneInfo(candidate)
        except ZoneInfoNotFoundError:
            continue
    logger.warning(
        "Timezone database is unavailable; falling back to UTC instead of %r",
        requested,
    )
    return timezone.utc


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
    whisper_beam_size: int = 1
    whisper_cpu_threads: int = 0
    preload_models: bool = True
    local_fastpath_enabled: bool = True
    local_timezone: str = "Europe/London"
    ha_url: str = ""
    ha_token: str = ""
    ha_status_entity: str = ""
    ha_battery_entity: str = ""
    ha_temperature_entity: str = ""
    assistant_name: str = "Jarvis"

    @property
    def callback_auth_required(self) -> bool:
        return bool(self.bridge_callback_token)


def load_settings() -> Settings:
    models_dir = Path(_env("MODELS_DIR", "/app/models"))
    whisper_device = _env("WHISPER_DEVICE", "cpu").lower() or "cpu"
    if whisper_device not in _WHISPER_DEVICES:
        raise ValueError(
            f"WHISPER_DEVICE must be one of {sorted(_WHISPER_DEVICES)}, got {whisper_device!r}"
        )
    whisper_beam_size = _env_int("WHISPER_BEAM_SIZE", 1)
    if whisper_beam_size < 1:
        raise ValueError("WHISPER_BEAM_SIZE must be >= 1")
    whisper_cpu_threads = _env_int("WHISPER_CPU_THREADS", 0)
    if whisper_cpu_threads < 0:
        raise ValueError("WHISPER_CPU_THREADS must be >= 0")
    local_timezone = _env("LOCAL_TIMEZONE", "Europe/London") or "Europe/London"
    try:
        ZoneInfo(local_timezone)
    except ZoneInfoNotFoundError as exc:
        if timezone_database_available():
            raise ValueError(
                f"LOCAL_TIMEZONE is not a valid IANA timezone: {local_timezone!r}"
            ) from exc
        logger.warning(
            "Timezone database is unavailable; LOCAL_TIMEZONE %r will fall back to UTC",
            local_timezone,
        )
        local_timezone = "UTC"
    return Settings(
        host=_env("HOST", "0.0.0.0"),
        port=_env_int("PORT", 3016),
        tony_webhook_url=_env("TONY_WEBHOOK_URL"),
        tony_webhook_secret=_env("TONY_WEBHOOK_SECRET"),
        bridge_callback_token=_env("BRIDGE_CALLBACK_TOKEN"),
        reply_timeout_seconds=float(_env("REPLY_TIMEOUT_SECONDS", "90") or "90"),
        stt_engine=_env("STT_ENGINE", "faster-whisper").lower(),
        whisper_model=_env("WHISPER_MODEL", "tiny.en") or "tiny.en",
        whisper_device=whisper_device,
        whisper_compute_type=_env("WHISPER_COMPUTE_TYPE", "int8") or "int8",
        whisper_language=_env("WHISPER_LANGUAGE", "en"),
        tts_engine=_env("TTS_ENGINE", "piper").lower(),
        piper_voice=_env("PIPER_VOICE", "en_GB-alan-medium"),
        piper_speaker=_env("PIPER_SPEAKER"),
        models_dir=models_dir,
        recent_turns_limit=_env_int("RECENT_TURNS_LIMIT", 40),
        whisper_beam_size=whisper_beam_size,
        whisper_cpu_threads=whisper_cpu_threads,
        preload_models=_env_bool("PRELOAD_MODELS", True),
        local_fastpath_enabled=_env_bool("LOCAL_FASTPATH_ENABLED", True),
        local_timezone=local_timezone,
        ha_url=_env("HA_URL"),
        ha_token=_env("HA_TOKEN"),
        ha_status_entity=_env("HA_STATUS_ENTITY"),
        ha_battery_entity=_env("HA_BATTERY_ENTITY"),
        ha_temperature_entity=_env("HA_TEMPERATURE_ENTITY"),
        assistant_name=_env("ASSISTANT_NAME", "Jarvis") or "Jarvis",
    )
