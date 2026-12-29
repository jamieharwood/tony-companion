"""Pi client configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from tony_companion.ui.avatar_spec import DEFAULT_ANIMATION_LEVEL, DEFAULT_THEME, NAME
from tony_companion.ui.face import resolve_animation_level
from tony_companion.ui.theme import apply_theme, parse_hex_color, resolve_theme_name


def _load_dotenv() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    for candidate in (Path.cwd() / ".env", Path(__file__).resolve().parents[1] / ".env"):
        if candidate.exists():
            load_dotenv(candidate)
            return


def _env(name: str, default: str = "") -> str:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip()


def _env_bool(name: str, default: bool) -> bool:
    raw = _env(name)
    if not raw:
        return default
    return raw.lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    raw = _env(name)
    return float(raw) if raw else default


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    return int(raw) if raw else default


def _avatar_fps() -> int:
    avatar = _env("AVATAR_FPS")
    if avatar:
        return max(1, int(avatar))
    legacy = _env("TARGET_FPS")
    if legacy:
        return max(1, int(legacy))
    return 30


def _capture_backend(value: str) -> str:
    backend = (value or "auto").strip().lower() or "auto"
    if backend not in {"auto", "arecord", "sounddevice"}:
        return "auto"
    return backend


@dataclass
class ClientConfig:
    ws_url: str
    cf_access_client_id: str
    cf_access_client_secret: str
    bridge_ws_token: str
    sample_rate: int
    channels: int
    audio_input_device: str
    audio_output_device: str
    audio_capture_backend: str
    vad_rms_threshold: float
    vad_silence_ms: int
    vad_min_speech_ms: int
    vad_max_utterance_ms: int
    wake_word_enabled: bool
    wake_word_model: str
    wake_word_threshold: float
    wake_word_inference_frames: int
    fullscreen: bool
    avatar_style: str
    state_path: Path
    screen_width: int
    screen_height: int
    target_fps: int
    display_rotation: str = "auto"
    demo: bool = False
    assistant_name: str = NAME
    avatar_theme: str = DEFAULT_THEME
    avatar_accent: str = ""
    animation_level: str = "rich"

    def websocket_headers(self) -> dict[str, str]:
        headers: dict[str, str] = {}
        if self.cf_access_client_id and self.cf_access_client_secret:
            headers["CF-Access-Client-Id"] = self.cf_access_client_id
            headers["CF-Access-Client-Secret"] = self.cf_access_client_secret
        if self.bridge_ws_token:
            headers["Authorization"] = f"Bearer {self.bridge_ws_token}"
        return headers


def default_state_path() -> Path:
    override = _env("STATE_PATH")
    if override:
        return Path(override)
    return Path.home() / ".config" / "tony-companion" / "state.json"


def load_config(*, demo: bool = False, fullscreen: bool | None = None) -> ClientConfig:
    _load_dotenv()
    style = _env("AVATAR_STYLE", "face").lower()
    if style not in {"face", "orb"}:
        style = "face"
    resolved_fullscreen = _env_bool("FULLSCREEN", True) if fullscreen is None else fullscreen
    avatar_theme = resolve_theme_name(_env("AVATAR_THEME", DEFAULT_THEME))
    avatar_accent = _env("AVATAR_ACCENT")
    animation_level = resolve_animation_level(_env("ANIMATION_LEVEL", DEFAULT_ANIMATION_LEVEL))
    apply_theme(avatar_theme, avatar_accent or None)
    return ClientConfig(
        ws_url=_env("TONY_WS_URL", "ws://192.168.86.101:3016/ws"),
        cf_access_client_id=_env("CF_ACCESS_CLIENT_ID"),
        cf_access_client_secret=_env("CF_ACCESS_CLIENT_SECRET"),
        bridge_ws_token=_env("BRIDGE_WS_TOKEN"),
        sample_rate=_env_int("SAMPLE_RATE", 16000),
        channels=_env_int("CHANNELS", 1),
        audio_input_device=_env("AUDIO_INPUT_DEVICE"),
        audio_output_device=_env("AUDIO_OUTPUT_DEVICE"),
        audio_capture_backend=_capture_backend(_env("AUDIO_CAPTURE_BACKEND", "auto")),
        vad_rms_threshold=_env_float("VAD_RMS_THRESHOLD", 0.018),
        vad_silence_ms=_env_int("VAD_SILENCE_MS", 1400),
        vad_min_speech_ms=_env_int("VAD_MIN_SPEECH_MS", 350),
        vad_max_utterance_ms=_env_int("VAD_MAX_UTTERANCE_MS", 15000),
        wake_word_enabled=_env_bool("WAKE_WORD_ENABLED", False),
        wake_word_model=_env("WAKE_WORD_MODEL", "hey_jarvis"),
        wake_word_threshold=_env_float("WAKE_WORD_THRESHOLD", 0.5),
        wake_word_inference_frames=max(1, _env_int("WAKE_WORD_INFERENCE_FRAMES", 1)),
        fullscreen=resolved_fullscreen,
        avatar_style=style,
        state_path=default_state_path(),
        screen_width=_env_int("SCREEN_WIDTH", 800),
        screen_height=_env_int("SCREEN_HEIGHT", 480),
        target_fps=_avatar_fps(),
        display_rotation=_env("DISPLAY_ROTATION", "auto") or "auto",
        demo=demo,
        assistant_name=_env("ASSISTANT_NAME", NAME) or NAME,
        avatar_theme=avatar_theme,
        avatar_accent=avatar_accent if parse_hex_color(avatar_accent) is not None else "",
        animation_level=animation_level,
    )
