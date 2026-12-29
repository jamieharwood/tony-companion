from __future__ import annotations

from tony_companion.config import load_config


_CLIENT_ENV = (
    "AVATAR_FPS",
    "TARGET_FPS",
    "VAD_SILENCE_MS",
    "WAKE_WORD_ENABLED",
    "WAKE_WORD_MODEL",
    "WAKE_WORD_THRESHOLD",
    "WAKE_WORD_INFERENCE_FRAMES",
    "ASSISTANT_NAME",
    "AVATAR_THEME",
    "AVATAR_ACCENT",
    "ANIMATION_LEVEL",
)


def _clear_client_env(monkeypatch) -> None:
    for name in _CLIENT_ENV:
        monkeypatch.delenv(name, raising=False)


def test_avatar_fps_defaults_to_30(monkeypatch):
    _clear_client_env(monkeypatch)
    config = load_config(demo=True, fullscreen=False)
    assert config.target_fps == 30


def test_avatar_fps_env_override(monkeypatch):
    _clear_client_env(monkeypatch)
    monkeypatch.setenv("AVATAR_FPS", "24")
    assert load_config(demo=True, fullscreen=False).target_fps == 24


def test_target_fps_still_honoured_when_avatar_fps_unset(monkeypatch):
    _clear_client_env(monkeypatch)
    monkeypatch.setenv("TARGET_FPS", "60")
    assert load_config(demo=True, fullscreen=False).target_fps == 60


def test_avatar_fps_takes_precedence_over_target_fps(monkeypatch):
    _clear_client_env(monkeypatch)
    monkeypatch.setenv("TARGET_FPS", "60")
    monkeypatch.setenv("AVATAR_FPS", "30")
    assert load_config(demo=True, fullscreen=False).target_fps == 30


def test_vad_silence_ms_defaults_to_1400(monkeypatch):
    _clear_client_env(monkeypatch)
    config = load_config(demo=True, fullscreen=False)
    assert config.vad_silence_ms == 1400


def test_vad_silence_ms_env_override(monkeypatch):
    _clear_client_env(monkeypatch)
    monkeypatch.setenv("VAD_SILENCE_MS", "900")
    assert load_config(demo=True, fullscreen=False).vad_silence_ms == 900


def test_wake_word_defaults(monkeypatch):
    _clear_client_env(monkeypatch)
    config = load_config(demo=True, fullscreen=False)
    assert config.wake_word_enabled is False
    assert config.wake_word_model == "hey_jarvis"
    assert config.wake_word_threshold == 0.5
    assert config.wake_word_inference_frames == 1


def test_wake_word_env_overrides(monkeypatch):
    _clear_client_env(monkeypatch)
    monkeypatch.setenv("WAKE_WORD_ENABLED", "true")
    monkeypatch.setenv("WAKE_WORD_MODEL", "/opt/tony/hey_tony.onnx")
    monkeypatch.setenv("WAKE_WORD_THRESHOLD", "0.7")
    monkeypatch.setenv("WAKE_WORD_INFERENCE_FRAMES", "2")
    config = load_config(demo=True, fullscreen=False)
    assert config.wake_word_enabled is True
    assert config.wake_word_model == "/opt/tony/hey_tony.onnx"
    assert config.wake_word_threshold == 0.7
    assert config.wake_word_inference_frames == 2


def test_assistant_name_defaults_to_jarvis(monkeypatch):
    _clear_client_env(monkeypatch)
    config = load_config(demo=True, fullscreen=False)
    assert config.assistant_name == "Jarvis"


def test_assistant_name_env_override(monkeypatch):
    _clear_client_env(monkeypatch)
    monkeypatch.setenv("ASSISTANT_NAME", "Jarvis")
    assert load_config(demo=True, fullscreen=False).assistant_name == "Jarvis"


def test_blank_assistant_name_falls_back_to_jarvis(monkeypatch):
    _clear_client_env(monkeypatch)
    monkeypatch.setenv("ASSISTANT_NAME", "   ")
    assert load_config(demo=True, fullscreen=False).assistant_name == "Jarvis"


def test_animation_level_defaults_to_rich(monkeypatch):
    _clear_client_env(monkeypatch)
    assert load_config(demo=True, fullscreen=False).animation_level == "rich"


def test_animation_level_env_override(monkeypatch):
    _clear_client_env(monkeypatch)
    monkeypatch.setenv("ANIMATION_LEVEL", "pi3")
    assert load_config(demo=True, fullscreen=False).animation_level == "pi3"
    monkeypatch.setenv("ANIMATION_LEVEL", "calm")
    assert load_config(demo=True, fullscreen=False).animation_level == "calm"
    monkeypatch.setenv("ANIMATION_LEVEL", "off")
    assert load_config(demo=True, fullscreen=False).animation_level == "off"
    monkeypatch.setenv("ANIMATION_LEVEL", "lively")
    assert load_config(demo=True, fullscreen=False).animation_level == "rich"
