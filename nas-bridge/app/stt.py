"""Pluggable speech-to-text engines."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

import numpy as np

from app.audio import pcm16_to_float
from app.config import Settings


class STTEngine(ABC):
    name: str

    @abstractmethod
    def transcribe(self, pcm16: bytes, sample_rate: int) -> str:
        raise NotImplementedError

    def preload(self) -> None:
        """Load and warm the engine. Fake engines leave this as a no-op."""
        return None


class FakeSTT(STTEngine):
    """Deterministic engine for unit tests and local dry-runs."""

    name = "fake"

    def __init__(self, transcript: str = "Hello Tony, this is a test.") -> None:
        self.transcript = transcript
        self.calls: list[tuple[int, int]] = []
        self.preload_calls = 0

    def transcribe(self, pcm16: bytes, sample_rate: int) -> str:
        self.calls.append((len(pcm16), sample_rate))
        if not pcm16:
            return ""
        return self.transcript

    def preload(self) -> None:
        self.preload_calls += 1


class FasterWhisperSTT(STTEngine):
    name = "faster-whisper"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._model = None

    def _load(self):
        if self._model is not None:
            return self._model
        from faster_whisper import WhisperModel

        download_root = str(self._settings.models_dir / "whisper")
        Path(download_root).mkdir(parents=True, exist_ok=True)
        self._model = WhisperModel(
            self._settings.whisper_model,
            device=self._settings.whisper_device,
            compute_type=self._settings.whisper_compute_type,
            cpu_threads=self._settings.whisper_cpu_threads,
            download_root=download_root,
        )
        return self._model

    def preload(self) -> None:
        model = self._load()
        silence = np.zeros(16000, dtype=np.float32)
        segments, _info = model.transcribe(
            silence,
            language=self._settings.whisper_language or None,
            vad_filter=False,
            beam_size=self._settings.whisper_beam_size,
        )
        list(segments)

    def transcribe(self, pcm16: bytes, sample_rate: int) -> str:
        if not pcm16:
            return ""
        audio = pcm16_to_float(pcm16)
        if sample_rate != 16000 and audio.size:
            duration = audio.size / float(sample_rate)
            target = max(1, int(round(duration * 16000)))
            src_x = np.linspace(0.0, 1.0, num=audio.size, endpoint=False)
            dst_x = np.linspace(0.0, 1.0, num=target, endpoint=False)
            audio = np.interp(dst_x, src_x, audio).astype(np.float32)
        model = self._load()
        segments, _info = model.transcribe(
            audio,
            language=self._settings.whisper_language or None,
            vad_filter=True,
            beam_size=self._settings.whisper_beam_size,
        )
        parts = [segment.text.strip() for segment in segments if segment.text]
        return " ".join(parts).strip()


def build_stt(settings: Settings) -> STTEngine:
    engine = settings.stt_engine
    if engine == "fake":
        return FakeSTT()
    if engine in {"faster-whisper", "whisper", "faster_whisper"}:
        return FasterWhisperSTT(settings)
    raise ValueError(f"Unknown STT engine: {engine}")
