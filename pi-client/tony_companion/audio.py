"""Audio capture/playback with SP-2000 USB preference and Bluetooth HFP fallback."""

from __future__ import annotations

import io
import logging
import math
import shutil
import subprocess
import threading
import wave
from dataclasses import dataclass
from typing import Any

import numpy as np

logger = logging.getLogger("tony.audio")

USB_NAME_MARKERS = ("sp-2000", "sp2000", "ca essential sp-2000")
DEVICE_NAME_MARKERS = ("ca essential", "sp-2000", "sp2000")
BT_NAME_MARKERS = ("ca essential sp", "ca essential")


@dataclass(frozen=True)
class AudioDevice:
    index: int | None
    name: str
    max_input_channels: int
    max_output_channels: int
    hostapi: str = ""
    kind: str = "other"

    @property
    def label(self) -> str:
        return self.name


def classify_device_name(name: str, hostapi: str = "") -> str:
    lowered = f"{name} {hostapi}".lower()
    usb_like = any(marker in lowered for marker in ("usb", "sp-2000", "sp2000"))
    named = any(marker in lowered for marker in DEVICE_NAME_MARKERS)
    if named and usb_like:
        return "usb"
    if named and any(marker in lowered for marker in BT_NAME_MARKERS):
        if "usb" not in lowered:
            return "bluetooth"
    if named and "usb" in lowered:
        return "usb"
    if "bluez" in lowered or "hfp" in lowered or "bluetooth" in lowered:
        return "bluetooth"
    return "other"


def rank_device(device: AudioDevice, *, for_input: bool) -> tuple[int, int]:
    channels = device.max_input_channels if for_input else device.max_output_channels
    if channels <= 0:
        return (99, 99)
    kind_rank = {"usb": 0, "bluetooth": 1, "other": 2}.get(device.kind, 3)
    named_bonus = 0 if any(marker in device.name.lower() for marker in DEVICE_NAME_MARKERS) else 1
    return (kind_rank, named_bonus)


def select_device(
    devices: list[AudioDevice],
    *,
    for_input: bool,
    preferred: str = "",
) -> AudioDevice | None:
    usable = [
        device
        for device in devices
        if (device.max_input_channels if for_input else device.max_output_channels) > 0
    ]
    if not usable:
        return None
    if preferred:
        lowered = preferred.lower()
        for device in usable:
            if lowered == str(device.index) or lowered in device.name.lower():
                return device
    ranked = sorted(usable, key=lambda device: rank_device(device, for_input=for_input))
    best = ranked[0]
    if best.kind in {"usb", "bluetooth"}:
        return best
    return None


def list_sounddevice_devices() -> list[AudioDevice]:
    try:
        import sounddevice as sd
    except Exception as exc:  # noqa: BLE001
        logger.info("sounddevice unavailable: %s", exc)
        return []
    try:
        hostapis = sd.query_hostapis()
        raw_devices = sd.query_devices()
    except Exception as exc:  # noqa: BLE001
        logger.info("Unable to query audio devices: %s", exc)
        return []
    devices: list[AudioDevice] = []
    for index, raw in enumerate(raw_devices):
        host_name = ""
        host_index = raw.get("hostapi")
        if isinstance(host_index, int) and 0 <= host_index < len(hostapis):
            host_name = str(hostapis[host_index].get("name") or "")
        name = str(raw.get("name") or f"device-{index}")
        devices.append(
            AudioDevice(
                index=index,
                name=name,
                max_input_channels=int(raw.get("max_input_channels") or 0),
                max_output_channels=int(raw.get("max_output_channels") or 0),
                hostapi=host_name,
                kind=classify_device_name(name, host_name),
            )
        )
    return devices


def resolve_devices(preferred_input: str = "", preferred_output: str = "") -> tuple[Any, Any]:
    devices = list_sounddevice_devices()
    input_dev = select_device(devices, for_input=True, preferred=preferred_input)
    output_dev = select_device(devices, for_input=False, preferred=preferred_output)
    input_id = None if input_dev is None else input_dev.index
    output_id = None if output_dev is None else output_dev.index
    if input_dev:
        logger.info("Using input device %s (%s)", input_dev.name, input_dev.kind)
    if output_dev:
        logger.info("Using output device %s (%s)", output_dev.name, output_dev.kind)
    return input_id, output_id


def pcm16_rms_envelope(pcm: bytes, sample_rate: int, hz: int = 30) -> list[float]:
    if not pcm or sample_rate <= 0:
        return [0.0]
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    hop = max(1, int(round(sample_rate / float(hz))))
    values: list[float] = []
    for start in range(0, samples.size, hop):
        window = samples[start : start + hop]
        if window.size == 0:
            continue
        values.append(float(math.sqrt(float(np.mean(np.square(window))))))
    if not values:
        return [0.0]
    peak = max(values)
    if peak <= 1e-8:
        return [0.0 for _ in values]
    return [min(1.0, value / peak) for value in values]


def query_speaker_muted() -> bool:
    """Return True when PipeWire reports the default sink as muted."""
    if not shutil.which("wpctl"):
        return False
    try:
        completed = subprocess.run(
            ["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"],
            check=False,
            capture_output=True,
            text=True,
            timeout=1.5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    output = f"{completed.stdout or ''} {completed.stderr or ''}"
    return "[MUTED]" in output.upper()


def set_speaker_mute(muted: bool) -> None:
    """Mute or unmute the default sink without blocking the UI thread."""

    def _apply() -> None:
        if not shutil.which("wpctl"):
            return
        try:
            subprocess.run(
                ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1" if muted else "0"],
                check=False,
                capture_output=True,
                timeout=1.5,
            )
        except (OSError, subprocess.TimeoutExpired):
            return

    threading.Thread(target=_apply, daemon=True, name="tony-speaker-mute").start()


def decode_wav(wav_bytes: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(wav_bytes), "rb") as wav_file:
        channels = wav_file.getnchannels()
        sample_rate = wav_file.getframerate()
        frames = wav_file.readframes(wav_file.getnframes())
        width = wav_file.getsampwidth()
    if width != 2:
        raise ValueError("Only 16-bit WAV playback is supported")
    samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    return samples, sample_rate


class AudioIO:
    def __init__(self, sample_rate: int = 16000, input_device: str = "", output_device: str = "") -> None:
        self.sample_rate = sample_rate
        self.input_device_pref = input_device
        self.output_device_pref = output_device
        self.input_device, self.output_device = resolve_devices(input_device, output_device)
        self._sd = None
        try:
            import sounddevice as sd

            self._sd = sd
        except Exception:  # noqa: BLE001
            self._sd = None

    def refresh_devices(self) -> None:
        self.input_device, self.output_device = resolve_devices(
            self.input_device_pref, self.output_device_pref
        )

    def record_chunk(self, frames: int) -> bytes:
        if self._sd is not None:
            try:
                recording = self._sd.rec(
                    frames,
                    samplerate=self.sample_rate,
                    channels=1,
                    dtype="int16",
                    device=self.input_device,
                )
                self._sd.wait()
                return recording.reshape(-1).tobytes()
            except Exception as exc:  # noqa: BLE001
                logger.warning("sounddevice capture failed, falling back to arecord: %s", exc)
        return self._arecord_chunk(frames)

    def play_wav(self, wav_bytes: bytes) -> None:
        samples, sample_rate = decode_wav(wav_bytes)
        if self._sd is not None:
            try:
                self._sd.play(samples, samplerate=sample_rate, device=self.output_device)
                self._sd.wait()
                return
            except Exception as exc:  # noqa: BLE001
                logger.warning("sounddevice playback failed, falling back to aplay: %s", exc)
        self._aplay(wav_bytes)

    def stop_playback(self) -> None:
        if self._sd is not None:
            try:
                self._sd.stop()
            except Exception:  # noqa: BLE001
                pass

    def _arecord_chunk(self, frames: int) -> bytes:
        if not shutil.which("arecord"):
            return b"\x00\x00" * frames
        duration = max(0.02, frames / float(self.sample_rate))
        command = [
            "arecord",
            "-q",
            "-f",
            "S16_LE",
            "-c",
            "1",
            "-r",
            str(self.sample_rate),
            "-d",
            str(max(1, int(math.ceil(duration)))),
            "-t",
            "raw",
        ]
        try:
            completed = subprocess.run(command, check=False, capture_output=True)
            data = completed.stdout[: frames * 2]
            if len(data) < frames * 2:
                data += b"\x00" * (frames * 2 - len(data))
            return data
        except OSError:
            return b"\x00\x00" * frames

    def _aplay(self, wav_bytes: bytes) -> None:
        if not shutil.which("aplay"):
            return
        try:
            subprocess.run(["aplay", "-q"], input=wav_bytes, check=False)
        except OSError:
            return
