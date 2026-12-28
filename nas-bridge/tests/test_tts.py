from __future__ import annotations

from pathlib import Path

import pytest

from app.config import Settings
from app.tts import PiperTTS, piper_voice_base_url, piper_voice_model_urls


HF_ROOT = "https://huggingface.co/rhasspy/piper-voices/resolve/main"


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
        tts_engine="piper",
        piper_voice="en_GB-alan-medium",
        piper_speaker="",
        models_dir=Path("/tmp/tony-models"),
        recent_turns_limit=20,
    )
    values.update(overrides)
    return Settings(**values)


def test_piper_voice_base_url_for_alba_medium():
    assert piper_voice_base_url("en_GB-alba-medium") == f"{HF_ROOT}/en/en_GB/alba/medium"


def test_piper_voice_base_url_for_alan_medium():
    assert piper_voice_base_url("en_GB-alan-medium") == f"{HF_ROOT}/en/en_GB/alan/medium"


def test_piper_voice_base_url_for_speaker_with_underscores():
    assert (
        piper_voice_base_url("en_GB-jenny_dioco-medium")
        == f"{HF_ROOT}/en/en_GB/jenny_dioco/medium"
    )
    assert (
        piper_voice_base_url("en_GB-northern_english_male-medium")
        == f"{HF_ROOT}/en/en_GB/northern_english_male/medium"
    )


def test_piper_voice_base_url_for_hyphenated_speaker():
    assert (
        piper_voice_base_url("en_US-john-doe-medium")
        == f"{HF_ROOT}/en/en_US/john-doe/medium"
    )


@pytest.mark.parametrize(
    "voice",
    ["", "alan", "en_GB-alan", "enGB-alan-medium", "en_GB--medium", "-alan-medium"],
)
def test_piper_voice_base_url_rejects_malformed_names(voice):
    with pytest.raises(ValueError, match="PIPER_VOICE"):
        piper_voice_base_url(voice)


def test_piper_voice_model_urls_include_onnx_and_json():
    onnx_url, json_url = piper_voice_model_urls("en_GB-alba-medium")
    base = f"{HF_ROOT}/en/en_GB/alba/medium"
    assert onnx_url == f"{base}/en_GB-alba-medium.onnx"
    assert json_url == f"{base}/en_GB-alba-medium.onnx.json"


def test_piper_voice_base_url_env_override(monkeypatch):
    monkeypatch.setenv("PIPER_VOICE_BASE_URL", "https://mirror.example/voices/custom/")
    assert piper_voice_base_url("en_GB-alba-medium") == "https://mirror.example/voices/custom"
    onnx_url, json_url = piper_voice_model_urls("en_GB-alba-medium")
    assert onnx_url == "https://mirror.example/voices/custom/en_GB-alba-medium.onnx"
    assert json_url == "https://mirror.example/voices/custom/en_GB-alba-medium.onnx.json"


def test_ensure_model_downloads_from_derived_voice_url(tmp_path, monkeypatch):
    downloads: list[tuple[str, Path]] = []

    def fake_urlretrieve(url, filename):
        path = Path(filename)
        path.write_bytes(b"model")
        downloads.append((url, path))
        return str(path), None

    monkeypatch.setattr("app.tts.urlretrieve", fake_urlretrieve)
    monkeypatch.delenv("PIPER_VOICE_BASE_URL", raising=False)

    tts = PiperTTS(_settings(piper_voice="en_GB-alba-medium", models_dir=tmp_path))
    onnx_path, json_path = tts.ensure_model()

    assert onnx_path == tmp_path / "piper" / "en_GB-alba-medium.onnx"
    assert json_path == tmp_path / "piper" / "en_GB-alba-medium.onnx.json"
    assert downloads == [
        (
            f"{HF_ROOT}/en/en_GB/alba/medium/en_GB-alba-medium.onnx",
            onnx_path,
        ),
        (
            f"{HF_ROOT}/en/en_GB/alba/medium/en_GB-alba-medium.onnx.json",
            json_path,
        ),
    ]
