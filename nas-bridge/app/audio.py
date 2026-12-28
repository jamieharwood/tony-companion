"""PCM16 / WAV helpers and the 30 Hz RMS amplitude envelope."""

from __future__ import annotations

import io
import math
import struct
import wave
from typing import Iterable

import numpy as np

ENVELOPE_HZ = 30
PCM_SAMPLE_RATE = 16000


def pcm16_to_float(pcm: bytes) -> np.ndarray:
    if not pcm:
        return np.zeros(0, dtype=np.float32)
    samples = np.frombuffer(pcm, dtype=np.int16)
    return samples.astype(np.float32) / 32768.0


def float_to_pcm16(samples: np.ndarray) -> bytes:
    clipped = np.clip(samples, -1.0, 1.0)
    return (clipped * 32767.0).astype(np.int16).tobytes()


def wav_bytes_from_pcm16(pcm: bytes, sample_rate: int, channels: int = 1) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(channels)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm)
    return buffer.getvalue()


def decode_wav_bytes(data: bytes) -> tuple[bytes, int, int]:
    """Decode a WAV payload to mono PCM16, preserving the original sample rate."""
    with wave.open(io.BytesIO(data), "rb") as wav_file:
        channels = wav_file.getnchannels()
        sample_width = wav_file.getsampwidth()
        sample_rate = wav_file.getframerate()
        frames = wav_file.readframes(wav_file.getnframes())
    if sample_width != 2:
        raise ValueError("Only 16-bit WAV audio is supported")
    pcm = frames
    if channels > 1:
        samples = np.frombuffer(pcm, dtype=np.int16).reshape(-1, channels)
        mono = samples.mean(axis=1).astype(np.int16)
        pcm = mono.tobytes()
        channels = 1
    return pcm, sample_rate, channels


def pcm16_from_wav_bytes(data: bytes) -> tuple[bytes, int, int]:
    pcm, sample_rate, channels = decode_wav_bytes(data)
    if sample_rate != PCM_SAMPLE_RATE:
        pcm = resample_pcm16(pcm, sample_rate, PCM_SAMPLE_RATE)
        sample_rate = PCM_SAMPLE_RATE
    return pcm, sample_rate, channels


def resample_pcm16(pcm: bytes, src_rate: int, dst_rate: int) -> bytes:
    if src_rate == dst_rate or not pcm:
        return pcm
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    duration = samples.shape[0] / float(src_rate)
    dst_count = max(1, int(round(duration * dst_rate)))
    src_x = np.linspace(0.0, 1.0, num=samples.shape[0], endpoint=False)
    dst_x = np.linspace(0.0, 1.0, num=dst_count, endpoint=False)
    resampled = np.interp(dst_x, src_x, samples)
    return np.clip(resampled, -32768, 32767).astype(np.int16).tobytes()


def rms_envelope(pcm: bytes, sample_rate: int, hz: int = ENVELOPE_HZ) -> list[float]:
    """Return a normalized 0.0–1.0 RMS envelope at `hz` frames per second."""
    samples = pcm16_to_float(pcm)
    if samples.size == 0 or sample_rate <= 0:
        return [0.0]
    hop = max(1, int(round(sample_rate / float(hz))))
    values: list[float] = []
    for start in range(0, samples.size, hop):
        window = samples[start : start + hop]
        if window.size == 0:
            continue
        rms = float(math.sqrt(float(np.mean(np.square(window)))))
        values.append(rms)
    if not values:
        return [0.0]
    peak = max(values)
    if peak <= 1e-8:
        return [0.0 for _ in values]
    return [min(1.0, value / peak) for value in values]


def sine_pcm16(
    duration_s: float,
    sample_rate: int = PCM_SAMPLE_RATE,
    freq: float = 220.0,
    amplitude: float = 0.35,
) -> bytes:
    count = max(1, int(duration_s * sample_rate))
    t = np.arange(count, dtype=np.float32) / float(sample_rate)
    wave_f = amplitude * np.sin(2.0 * math.pi * freq * t)
    fade = min(count // 8, int(0.02 * sample_rate) or 1)
    if fade > 0:
        ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
        wave_f[:fade] *= ramp
        wave_f[-fade:] *= ramp[::-1]
    return float_to_pcm16(wave_f)


def concat_pcm(chunks: Iterable[bytes]) -> bytes:
    return b"".join(chunks)


def pcm_duration_seconds(pcm: bytes, sample_rate: int) -> float:
    if sample_rate <= 0:
        return 0.0
    return (len(pcm) / 2) / float(sample_rate)


def pack_pcm16_sample(value: int) -> bytes:
    return struct.pack("<h", max(-32768, min(32767, value)))
