"""Audio capture/playback with SP-2000 USB preference and Bluetooth HFP fallback."""

from __future__ import annotations

import io
import logging
import math
import shutil
import subprocess
import sys
import threading
import wave
from dataclasses import dataclass
from typing import Any

import numpy as np

from tony_companion.vad import chunk_rms

logger = logging.getLogger("tony.audio")

USB_NAME_MARKERS = ("sp-2000", "sp2000", "ca essential sp-2000")
DEVICE_NAME_MARKERS = ("ca essential", "sp-2000", "sp2000")
BT_NAME_MARKERS = ("ca essential sp", "ca essential")
CAPTURE_BACKENDS = {"auto", "arecord", "sounddevice"}


def normalize_capture_backend(value: str) -> str:
    backend = (value or "auto").strip().lower() or "auto"
    if backend not in CAPTURE_BACKENDS:
        return "auto"
    return backend


def alsa_device_name(name: str) -> str:
    """Return a named ALSA/PipeWire device, ignoring PortAudio integer indexes."""
    cleaned = (name or "").strip()
    if not cleaned or cleaned.isdigit():
        return ""
    return cleaned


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


@dataclass(frozen=True)
class CaptureStats:
    bytes: int
    duration_s: float
    rms: float
    peak: int


class ContinuousCapture:
    """One open PCM16 capture for a single talk turn."""

    def __init__(self, audio: AudioIO, chunk_frames: int) -> None:
        self._audio = audio
        self.chunk_frames = max(1, int(chunk_frames))
        self.last_rms = 0.0
        self._lock = threading.Lock()
        self._closed = False
        self._stats: CaptureStats | None = None
        self._stream: Any = None
        self._process: subprocess.Popen[bytes] | None = None
        self._bytes = 0
        self._sample_count = 0
        self._sum_squares = 0.0
        self._peak = 0
        self._open()

    @property
    def closed(self) -> bool:
        return self._closed

    def _open(self) -> None:
        backend = normalize_capture_backend(getattr(self._audio, "capture_backend", "auto"))
        if backend == "sounddevice":
            if self._open_sounddevice():
                return
            self._start_arecord()
            return
        if backend == "arecord":
            if self._start_arecord():
                return
            self._open_sounddevice()
            return
        if self._should_prefer_arecord() and self._start_arecord():
            return
        if self._open_sounddevice():
            return
        self._start_arecord()

    def _should_prefer_arecord(self) -> bool:
        return sys.platform.startswith("linux") and bool(shutil.which("arecord"))

    def _open_sounddevice(self) -> bool:
        sd = self._audio._sd
        if sd is None:
            return False
        try:
            stream = sd.InputStream(
                samplerate=self._audio.sample_rate,
                channels=1,
                dtype="int16",
                device=self._audio.input_device,
                blocksize=self.chunk_frames,
            )
            stream.start()
            self._stream = stream
            logger.info(
                "Opened continuous InputStream samplerate=%s blocksize=%s device=%s",
                self._audio.sample_rate,
                self.chunk_frames,
                self._audio.input_device,
            )
            return True
        except Exception as exc:  # noqa: BLE001
            logger.warning("sounddevice InputStream failed, falling back to arecord: %s", exc)
            self._close_stream()
            return False

    def _start_arecord(self) -> bool:
        if self._process is not None:
            return True
        if not shutil.which("arecord"):
            logger.warning("No capture backend available; feeding silence")
            return False
        command = ["arecord", "-q"]
        device = alsa_device_name(getattr(self._audio, "input_device_name", ""))
        if device:
            command.extend(["-D", device])
        command.extend(
            [
                "-f",
                "S16_LE",
                "-c",
                "1",
                "-r",
                str(self._audio.sample_rate),
                "-t",
                "raw",
            ]
        )
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            logger.warning("Unable to start arecord: %s", exc)
            return False
        if process.stdout is None or process.poll() is not None:
            logger.warning("arecord failed to start")
            self._process = process
            self._stop_arecord()
            return False
        self._process = process
        logger.info(
            "Opened continuous arecord capture samplerate=%s device=%s",
            self._audio.sample_rate,
            device or "default",
        )
        return True

    def read(self, frames: int | None = None) -> bytes:
        count = self.chunk_frames if frames is None else max(1, int(frames))
        needed = count * 2
        with self._lock:
            closed = self._closed
            stream = self._stream
            process = self._process
        if closed:
            return b"\x00" * needed
        pcm = b""
        try:
            if stream is not None:
                data, overflowed = stream.read(count)
                if overflowed:
                    logger.warning("InputStream overflow during capture")
                pcm = np.asarray(data, dtype=np.int16).reshape(-1).tobytes()
            elif process is not None and process.stdout is not None:
                pcm = process.stdout.read(needed) or b""
            else:
                pcm = b"\x00" * needed
        except Exception as exc:  # noqa: BLE001
            if not self._closed:
                logger.warning("Capture read failed: %s", exc)
            pcm = b""
        if len(pcm) < needed:
            pcm += b"\x00" * (needed - len(pcm))
        elif len(pcm) > needed:
            pcm = pcm[:needed]
        with self._lock:
            if self._closed:
                return pcm
            self._ingest(pcm)
        return pcm

    def reset_stats(self) -> None:
        """Start a new turn's byte/duration counters without closing the mic."""
        with self._lock:
            if self._closed:
                return
            self._bytes = 0
            self._sample_count = 0
            self._sum_squares = 0.0
            self._peak = 0
            self.last_rms = 0.0
            self._stats = None

    def _ingest(self, pcm: bytes) -> None:
        samples = np.frombuffer(pcm, dtype=np.int16)
        self._bytes += len(pcm)
        if samples.size == 0:
            self.last_rms = 0.0
            return
        peak = int(np.max(np.abs(samples.astype(np.int32))))
        self._peak = max(self._peak, peak)
        floats = samples.astype(np.float32) / 32768.0
        self._sum_squares += float(np.sum(np.square(floats)))
        self._sample_count += int(samples.size)
        self.last_rms = chunk_rms(pcm)

    def close(self) -> CaptureStats:
        with self._lock:
            if self._stats is not None:
                return self._stats
            self._closed = True
            self._close_stream()
            self._stop_arecord()
            duration_s = (
                self._sample_count / float(self._audio.sample_rate) if self._audio.sample_rate else 0.0
            )
            rms = (
                math.sqrt(self._sum_squares / float(self._sample_count)) if self._sample_count else 0.0
            )
            stats = CaptureStats(
                bytes=self._bytes,
                duration_s=duration_s,
                rms=rms,
                peak=self._peak,
            )
            self._stats = stats
        logger.info(
            "Recording finished: %s bytes, %.2fs, rms=%.4f, peak=%s",
            stats.bytes,
            stats.duration_s,
            stats.rms,
            stats.peak,
        )
        return stats

    def _close_stream(self) -> None:
        stream = self._stream
        self._stream = None
        if stream is None:
            return
        try:
            stream.stop()
        except Exception:  # noqa: BLE001
            pass
        try:
            stream.close()
        except Exception:  # noqa: BLE001
            pass

    def _stop_arecord(self) -> None:
        process = self._process
        self._process = None
        if process is None:
            return
        try:
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                process.kill()
                try:
                    process.wait(timeout=1.0)
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            try:
                process.kill()
            except Exception:  # noqa: BLE001
                pass
            try:
                process.wait(timeout=1.0)
            except Exception:  # noqa: BLE001
                pass
        stdout = process.stdout
        if stdout is not None:
            try:
                stdout.close()
            except Exception:  # noqa: BLE001
                pass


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
    def __init__(
        self,
        sample_rate: int = 16000,
        input_device: str = "",
        output_device: str = "",
        capture_backend: str = "auto",
    ) -> None:
        self.sample_rate = sample_rate
        self.input_device_pref = input_device
        self.output_device_pref = output_device
        self.input_device_name = (input_device or "").strip()
        self.output_device_name = (output_device or "").strip()
        self.capture_backend = normalize_capture_backend(capture_backend)
        self.input_device, self.output_device = resolve_devices(input_device, output_device)
        self._sd = None
        try:
            import sounddevice as sd

            self._sd = sd
        except Exception:  # noqa: BLE001
            self._sd = None
        self._capture: ContinuousCapture | None = None
        self._capture_lock = threading.Lock()

    def active_capture(self) -> ContinuousCapture | None:
        with self._capture_lock:
            capture = self._capture
            if capture is None or capture.closed:
                return None
            return capture

    def refresh_devices(self) -> None:
        self.input_device, self.output_device = resolve_devices(
            self.input_device_pref, self.output_device_pref
        )

    def start_capture(self, chunk_frames: int, *, reuse: bool = False) -> ContinuousCapture:
        with self._capture_lock:
            if reuse and self._capture is not None and not self._capture.closed:
                return self._capture
            if self._capture is not None:
                self._capture.close()
            capture = ContinuousCapture(self, chunk_frames)
            self._capture = capture
            return capture

    def stop_capture(self) -> CaptureStats | None:
        with self._capture_lock:
            capture = self._capture
            self._capture = None
        if capture is None:
            return None
        return capture.close()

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
        command = ["arecord", "-q"]
        device = alsa_device_name(self.input_device_name)
        if device:
            command.extend(["-D", device])
        command.extend(
            [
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
        )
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
        command = ["aplay", "-q"]
        device = alsa_device_name(self.output_device_name)
        if device:
            command.extend(["-D", device])
        try:
            subprocess.run(command, input=wav_bytes, check=False)
        except OSError:
            return
