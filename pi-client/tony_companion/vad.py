"""Simple RMS voice-activity detector for tap-to-talk auto-stop."""

from __future__ import annotations

import math

import numpy as np


def chunk_rms(pcm16: bytes) -> float:
    if not pcm16:
        return 0.0
    samples = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
    if samples.size == 0:
        return 0.0
    return float(math.sqrt(float(np.mean(np.square(samples)))))


class VoiceActivityDetector:
    def __init__(
        self,
        sample_rate: int = 16000,
        rms_threshold: float = 0.018,
        silence_ms: int = 1400,
        min_speech_ms: int = 350,
        max_utterance_ms: int = 15000,
    ) -> None:
        self.sample_rate = sample_rate
        self.rms_threshold = rms_threshold
        self.silence_ms = silence_ms
        self.min_speech_ms = min_speech_ms
        self.max_utterance_ms = max_utterance_ms
        self.reset()

    def reset(self) -> None:
        self.elapsed_ms = 0.0
        self.speech_ms = 0.0
        self.silence_run_ms = 0.0
        self.heard_speech = False

    def feed(self, pcm16: bytes) -> str:
        """Return 'continue', 'stop', or 'timeout'."""
        samples = 0 if not pcm16 else len(pcm16) // 2
        duration_ms = (samples / float(self.sample_rate)) * 1000.0 if self.sample_rate else 0.0
        self.elapsed_ms += duration_ms
        rms = chunk_rms(pcm16)
        if rms >= self.rms_threshold:
            self.heard_speech = True
            self.speech_ms += duration_ms
            self.silence_run_ms = 0.0
        elif self.heard_speech:
            self.silence_run_ms += duration_ms

        if self.elapsed_ms >= self.max_utterance_ms:
            return "timeout"
        if (
            self.heard_speech
            and self.speech_ms >= self.min_speech_ms
            and self.silence_run_ms >= self.silence_ms
        ):
            return "stop"
        return "continue"
