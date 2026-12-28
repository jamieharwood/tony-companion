"""Pluggable text-to-speech engines."""

from __future__ import annotations

import io
import os
import wave
from abc import ABC, abstractmethod
from pathlib import Path
from urllib.request import urlretrieve

from app.audio import sine_pcm16, wav_bytes_from_pcm16
from app.config import Settings

HF_PIPER_VOICES_ROOT = "https://huggingface.co/rhasspy/piper-voices/resolve/main"
_PIPER_VOICE_SHAPE = "<lang>_<REGION>-<speaker>-<quality>"


def parse_piper_voice(voice: str) -> tuple[str, str, str, str]:
    """Split a Piper voice id into (lang, locale, speaker, quality)."""
    name = (voice or "").strip()
    malformed = f"PIPER_VOICE must look like {_PIPER_VOICE_SHAPE}, got {voice!r}"
    if name.count("-") < 2:
        raise ValueError(malformed)
    locale, rest = name.split("-", 1)
    speaker, quality = rest.rsplit("-", 1)
    lang, separator, region = locale.partition("_")
    if not separator or not lang or not region or not speaker or not quality:
        raise ValueError(malformed)
    return lang, locale, speaker, quality


def piper_voice_base_url(voice: str) -> str:
    """Return the directory URL that holds `<voice>.onnx` and `.onnx.json`."""
    override = os.environ.get("PIPER_VOICE_BASE_URL", "").strip()
    if override:
        return override.rstrip("/")
    lang, locale, speaker, quality = parse_piper_voice(voice)
    return f"{HF_PIPER_VOICES_ROOT}/{lang}/{locale}/{speaker}/{quality}"


def piper_voice_model_urls(voice: str) -> tuple[str, str]:
    base = piper_voice_base_url(voice)
    return f"{base}/{voice}.onnx", f"{base}/{voice}.onnx.json"


class TTSEngine(ABC):
    name: str
    sample_rate: int

    @abstractmethod
    def synthesize(self, text: str) -> tuple[bytes, int]:
        """Return (wav_bytes, sample_rate)."""
        raise NotImplementedError

    def preload(self) -> None:
        """Load and warm the engine. Fake engines leave this as a no-op."""
        return None


class FakeTTS(TTSEngine):
    name = "fake"
    sample_rate = 16000

    def __init__(self) -> None:
        self.preload_calls = 0

    def preload(self) -> None:
        self.preload_calls += 1

    def synthesize(self, text: str) -> tuple[bytes, int]:
        duration = min(2.4, max(0.45, 0.08 * max(1, len(text.split()))))
        pcm = sine_pcm16(duration_s=duration, sample_rate=self.sample_rate, freq=196.0)
        return wav_bytes_from_pcm16(pcm, self.sample_rate), self.sample_rate


class PiperTTS(TTSEngine):
    name = "piper"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._voice = None
        self.sample_rate = 22050

    def _voice_paths(self) -> tuple[Path, Path]:
        voice = self._settings.piper_voice
        model_dir = self._settings.models_dir / "piper"
        return model_dir / f"{voice}.onnx", model_dir / f"{voice}.onnx.json"

    def ensure_model(self) -> tuple[Path, Path]:
        onnx_path, json_path = self._voice_paths()
        onnx_path.parent.mkdir(parents=True, exist_ok=True)
        voice = self._settings.piper_voice
        onnx_url, json_url = piper_voice_model_urls(voice)
        if not onnx_path.exists():
            urlretrieve(onnx_url, onnx_path)
        if not json_path.exists():
            urlretrieve(json_url, json_path)
        return onnx_path, json_path

    def _load(self):
        if self._voice is not None:
            return self._voice
        from piper import PiperVoice

        onnx_path, json_path = self.ensure_model()
        self._voice = PiperVoice.load(str(onnx_path), config_path=str(json_path))
        self.sample_rate = int(getattr(self._voice.config, "sample_rate", 22050))
        return self._voice

    def preload(self) -> None:
        self._load()
        self.synthesize("Ready.")

    def synthesize(self, text: str) -> tuple[bytes, int]:
        spoken = (text or "").strip() or "I have nothing to say."
        voice = self._load()
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav_file:
            voice.synthesize(spoken, wav_file)
        wav_bytes = buffer.getvalue()
        with wave.open(io.BytesIO(wav_bytes), "rb") as wav_file:
            sample_rate = wav_file.getframerate()
        self.sample_rate = sample_rate
        return wav_bytes, sample_rate


def build_tts(settings: Settings) -> TTSEngine:
    engine = settings.tts_engine
    if engine == "fake":
        return FakeTTS()
    if engine == "piper":
        return PiperTTS(settings)
    raise ValueError(f"Unknown TTS engine: {engine}")
