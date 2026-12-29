from __future__ import annotations

import io
import logging
import subprocess
import time
import wave
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest

from tony_companion.app import CompanionApp
from tony_companion.audio import AudioIO, alsa_device_name
from tony_companion.config import load_config
from tony_companion.vad import chunk_rms


def _pcm_chunk(frames: int, amplitude: int = 4000) -> bytes:
    samples = np.full(frames, amplitude, dtype=np.int16)
    return samples.tobytes()


class FakeInputStream:
    instances: list["FakeInputStream"] = []

    def __init__(self, **kwargs) -> None:
        self.kwargs = kwargs
        self.started = False
        self.stopped = False
        self.closed = False
        self.read_calls = 0
        self.blocksize = int(kwargs.get("blocksize") or 0)
        FakeInputStream.instances.append(self)

    def start(self) -> None:
        self.started = True

    def read(self, frames: int):
        if self.closed or self.stopped:
            raise RuntimeError("stream is closed")
        self.read_calls += 1
        data = np.frombuffer(_pcm_chunk(frames), dtype=np.int16).reshape(-1, 1)
        return data, False

    def stop(self) -> None:
        self.stopped = True

    def close(self) -> None:
        self.closed = True


class FakeSoundDevice:
    def __init__(self) -> None:
        self.rec_calls = 0
        self.wait_calls = 0
        FakeInputStream.instances = []

    def rec(self, frames, **_kwargs):
        self.rec_calls += 1
        return np.zeros((frames, 1), dtype=np.int16)

    def wait(self) -> None:
        self.wait_calls += 1

    def InputStream(self, **kwargs):
        return FakeInputStream(**kwargs)

    def play(self, *_args, **_kwargs) -> None:
        return None

    def stop(self) -> None:
        return None

    def query_devices(self):
        return []

    def query_hostapis(self):
        return []


class FakeStdout:
    def __init__(self, amplitude: int = 1200) -> None:
        self.amplitude = amplitude
        self.reads: list[int] = []
        self.closed = False

    def read(self, size: int) -> bytes:
        self.reads.append(size)
        return _pcm_chunk(size // 2, amplitude=self.amplitude)

    def close(self) -> None:
        self.closed = True


class FakeProcess:
    def __init__(self, *, hang_on_terminate: bool = False, fail_immediately: bool = False) -> None:
        self.stdout = FakeStdout()
        self.terminated = False
        self.killed = False
        self.waited = False
        self.wait_timeouts: list[float | None] = []
        self.hang_on_terminate = hang_on_terminate
        self.fail_immediately = fail_immediately
        self.returncode: int | None = 1 if fail_immediately else None

    def terminate(self) -> None:
        self.terminated = True
        if not self.hang_on_terminate:
            self.returncode = 0

    def wait(self, timeout=None) -> int:
        self.waited = True
        self.wait_timeouts.append(timeout)
        if self.hang_on_terminate and not self.killed:
            raise subprocess.TimeoutExpired(cmd="arecord", timeout=timeout or 0)
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9

    def poll(self):
        if self.fail_immediately:
            return 1
        if self.killed or (self.terminated and not self.hang_on_terminate):
            return 0 if self.returncode is None else self.returncode
        return self.returncode


def _which_map(*available: str):
    names = set(available)

    def _which(name: str):
        return f"/usr/bin/{name}" if name in names else None

    return _which


def _patch_arecord_popen(monkeypatch, factory):
    real_popen = subprocess.Popen

    def fake_popen(command, **kwargs):
        argv = list(command)
        if argv and argv[0] == "arecord":
            return factory(argv, kwargs)
        return real_popen(command, **kwargs)

    monkeypatch.setattr("tony_companion.audio.subprocess.Popen", fake_popen)


@pytest.fixture
def audio(monkeypatch) -> AudioIO:
    monkeypatch.setattr("tony_companion.audio.resolve_devices", lambda *_args, **_kwargs: (None, None))
    monkeypatch.setattr("tony_companion.audio.shutil.which", _which_map())
    io_backend = AudioIO(sample_rate=16000)
    io_backend._sd = FakeSoundDevice()
    return io_backend


def test_alsa_device_name_keeps_pipewire_and_drops_portaudio_index():
    assert alsa_device_name("pipewire") == "pipewire"
    assert alsa_device_name("default") == "default"
    assert alsa_device_name("hw:1,0") == "hw:1,0"
    assert alsa_device_name("3") == ""
    assert alsa_device_name("") == ""


def test_audioio_keeps_original_pipewire_device_name(monkeypatch):
    monkeypatch.setattr("tony_companion.audio.resolve_devices", lambda *_args, **_kwargs: (3, 3))
    audio_io = AudioIO(sample_rate=16000, input_device="pipewire", output_device="pipewire")
    assert audio_io.input_device == 3
    assert audio_io.input_device_name == "pipewire"
    assert audio_io.output_device_name == "pipewire"


def test_continuous_input_stream_opens_once_for_many_chunks(audio: AudioIO):
    frames = 800
    capture = audio.start_capture(frames)
    chunks = [capture.read() for _ in range(6)]
    stats = capture.close()

    assert len(FakeInputStream.instances) == 1
    stream = FakeInputStream.instances[0]
    assert stream.kwargs["samplerate"] == 16000
    assert stream.kwargs["channels"] == 1
    assert stream.kwargs["dtype"] == "int16"
    assert stream.kwargs["blocksize"] == frames
    assert stream.started is True
    assert stream.read_calls == 6
    assert stream.stopped is True
    assert stream.closed is True
    assert audio._sd.rec_calls == 0
    assert all(len(chunk) == frames * 2 for chunk in chunks)
    assert stats.bytes == frames * 2 * 6
    assert stats.duration_s == pytest.approx(6 * frames / 16000)
    assert stats.peak == 4000
    assert stats.rms > 0.05
    assert capture.last_rms > 0.05


def test_reset_stats_drops_idle_wake_history(audio: AudioIO):
    capture = audio.start_capture(320)
    for _ in range(12):
        capture.read()
    capture.reset_stats()
    capture.read()
    stats = capture.close()
    assert stats.bytes == 640
    assert stats.duration_s == pytest.approx(320 / 16000)


def test_capture_close_is_idempotent_and_logs_summary(audio: AudioIO, caplog):
    caplog.set_level(logging.INFO, logger="tony.audio")
    capture = audio.start_capture(320)
    capture.read()
    first = capture.close()
    second = capture.close()
    assert first.bytes == second.bytes == 640
    assert FakeInputStream.instances[0].closed is True
    assert any("Recording finished" in record.message for record in caplog.records)
    summary = next(record.message for record in caplog.records if "Recording finished" in record.message)
    assert "bytes" in summary
    assert "rms" in summary.lower()
    assert "peak" in summary.lower()


def test_sounddevice_backend_used_when_explicitly_requested(monkeypatch):
    monkeypatch.setattr("tony_companion.audio.resolve_devices", lambda *_args, **_kwargs: (None, None))
    monkeypatch.setattr("tony_companion.audio.sys.platform", "linux")
    monkeypatch.setattr("tony_companion.audio.shutil.which", _which_map("arecord"))
    popen_calls: list[list[str]] = []

    def factory(argv, _kwargs):
        popen_calls.append(argv)
        raise AssertionError("sounddevice backend must not start arecord")

    audio_io = AudioIO(sample_rate=16000, capture_backend="sounddevice")
    audio_io._sd = FakeSoundDevice()
    _patch_arecord_popen(monkeypatch, factory)
    capture = audio_io.start_capture(160)
    capture.read()
    capture.close()
    assert popen_calls == []
    assert len(FakeInputStream.instances) == 1
    assert FakeInputStream.instances[0].closed is True


def test_auto_mode_prefers_arecord_with_pipewire_device(monkeypatch, caplog):
    caplog.set_level(logging.INFO, logger="tony.audio")
    monkeypatch.setattr("tony_companion.audio.resolve_devices", lambda *_args, **_kwargs: (3, 3))
    monkeypatch.setattr("tony_companion.audio.sys.platform", "linux")
    monkeypatch.setattr("tony_companion.audio.shutil.which", _which_map("arecord"))
    popen_calls: list[list[str]] = []
    processes: list[FakeProcess] = []

    def factory(argv, kwargs):
        assert kwargs.get("stdout") == subprocess.PIPE
        popen_calls.append(argv)
        process = FakeProcess()
        processes.append(process)
        return process

    audio_io = AudioIO(sample_rate=16000, input_device="pipewire", capture_backend="auto")
    audio_io._sd = FakeSoundDevice()
    _patch_arecord_popen(monkeypatch, factory)
    monkeypatch.setattr(
        "tony_companion.audio.subprocess.run",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("per-chunk arecord is not allowed")),
    )

    capture = audio_io.start_capture(800)
    chunks = [capture.read() for _ in range(4)]
    stats = capture.close()

    assert audio_io.input_device == 3
    assert audio_io.input_device_name == "pipewire"
    assert len(popen_calls) == 1
    command = popen_calls[0]
    assert command[:3] == ["arecord", "-q", "-D"]
    assert command[3] == "pipewire"
    assert "-f" in command and "S16_LE" in command
    assert "-c" in command and "1" in command
    assert "-r" in command and "16000" in command
    assert "-t" in command and "raw" in command
    assert "-d" not in command
    assert FakeInputStream.instances == []
    assert processes[0].stdout.reads == [1600, 1600, 1600, 1600]
    assert all(len(chunk) == 1600 for chunk in chunks)
    assert stats.bytes == 6400
    assert stats.duration_s == pytest.approx(4 * 800 / 16000)
    assert stats.peak == 1200
    assert stats.rms > 0.02
    assert processes[0].terminated is True
    assert processes[0].waited is True
    assert processes[0].stdout.closed is True
    assert any("Recording finished" in record.message for record in caplog.records)
    summary = next(record.message for record in caplog.records if "Recording finished" in record.message)
    assert "rms" in summary.lower()
    assert "peak" in summary.lower()


def test_arecord_fallback_uses_one_continuous_process(monkeypatch):
    monkeypatch.setattr("tony_companion.audio.resolve_devices", lambda *_args, **_kwargs: (None, None))
    popen_calls: list[list[str]] = []
    processes: list[FakeProcess] = []

    def factory(argv, _kwargs):
        popen_calls.append(argv)
        process = FakeProcess()
        processes.append(process)
        return process

    monkeypatch.setattr("tony_companion.audio.shutil.which", _which_map("arecord"))
    _patch_arecord_popen(monkeypatch, factory)
    monkeypatch.setattr(
        "tony_companion.audio.subprocess.run",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("per-chunk arecord is not allowed")),
    )

    audio_io = AudioIO(sample_rate=16000)
    audio_io._sd = None
    capture = audio_io.start_capture(400)
    chunks = [capture.read() for _ in range(4)]
    stats = capture.close()

    assert len(popen_calls) == 1
    command = popen_calls[0]
    assert command[0] == "arecord"
    assert "-t" in command and "raw" in command
    assert "-d" not in command
    assert processes[0].stdout.reads == [800, 800, 800, 800]
    assert all(len(chunk) == 800 for chunk in chunks)
    assert stats.bytes == 3200
    assert stats.peak == 1200
    assert processes[0].terminated is True
    assert processes[0].stdout.closed is True


def test_arecord_close_kills_after_terminate_timeout(monkeypatch):
    monkeypatch.setattr("tony_companion.audio.resolve_devices", lambda *_args, **_kwargs: (None, None))
    monkeypatch.setattr("tony_companion.audio.sys.platform", "linux")
    monkeypatch.setattr("tony_companion.audio.shutil.which", _which_map("arecord"))
    processes: list[FakeProcess] = []

    def factory(_argv, _kwargs):
        process = FakeProcess(hang_on_terminate=True)
        processes.append(process)
        return process

    audio_io = AudioIO(sample_rate=16000, input_device="pipewire")
    audio_io._sd = FakeSoundDevice()
    _patch_arecord_popen(monkeypatch, factory)
    capture = audio_io.start_capture(160)
    capture.read()
    capture.close()

    process = processes[0]
    assert process.terminated is True
    assert process.killed is True
    assert process.waited is True
    assert 1.0 in process.wait_timeouts
    assert process.stdout.closed is True


def test_auto_falls_back_to_sounddevice_when_arecord_fails_to_start(monkeypatch):
    monkeypatch.setattr("tony_companion.audio.resolve_devices", lambda *_args, **_kwargs: (None, None))
    monkeypatch.setattr("tony_companion.audio.sys.platform", "linux")
    monkeypatch.setattr("tony_companion.audio.shutil.which", _which_map("arecord"))

    def factory(_argv, _kwargs):
        return FakeProcess(fail_immediately=True)

    audio_io = AudioIO(sample_rate=16000, input_device="pipewire")
    audio_io._sd = FakeSoundDevice()
    _patch_arecord_popen(monkeypatch, factory)
    capture = audio_io.start_capture(160)
    chunk = capture.read()
    capture.close()
    assert len(chunk) == 320
    assert len(FakeInputStream.instances) == 1
    assert FakeInputStream.instances[0].started is True


def test_record_chunk_remains_available_for_wake_word(audio: AudioIO):
    chunk = audio.record_chunk(160)
    assert len(chunk) == 320
    assert audio._sd.rec_calls == 1


def test_play_wav_falls_back_to_aplay_with_named_device(monkeypatch):
    monkeypatch.setattr("tony_companion.audio.resolve_devices", lambda *_args, **_kwargs: (None, None))
    monkeypatch.setattr("tony_companion.audio.shutil.which", _which_map("aplay"))
    runs: list[list[str]] = []

    def fake_run(command, **kwargs):
        runs.append(list(command))
        assert kwargs.get("input")
        return MagicMock(returncode=0)

    monkeypatch.setattr("tony_companion.audio.subprocess.run", fake_run)
    audio_io = AudioIO(sample_rate=16000, output_device="pipewire")
    audio_io._sd = None
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16000)
        wav_file.writeframes(b"\x00\x00" * 16)
    audio_io.play_wav(buffer.getvalue())
    assert runs == [["aplay", "-q", "-D", "pipewire"]]


def test_capture_loop_uses_one_stream_and_updates_live_amplitude(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STATE_PATH", str(tmp_path / "state.json"))
    config = load_config(demo=False, fullscreen=False)
    config.state_path = tmp_path / "state.json"
    config.vad_max_utterance_ms = 60_000
    app = CompanionApp(config)

    class FakeCapture:
        def __init__(self) -> None:
            self.reads = 0
            self.closed = False
            self.last_rms = 0.0

        def read(self, frames: int | None = None) -> bytes:
            count = frames or 800
            self.reads += 1
            chunk = _pcm_chunk(count, amplitude=8000)
            self.last_rms = chunk_rms(chunk)
            if self.reads >= 3:
                app.recording = False
            return chunk

        def close(self):
            self.closed = True
            return MagicMock(bytes=self.reads * 1600, duration_s=0.15, rms=self.last_rms, peak=8000)

    class FakeAudio:
        def __init__(self) -> None:
            self.start_calls = 0
            self.record_chunk_calls = 0
            self.capture = FakeCapture()

        def start_capture(self, chunk_frames: int):
            self.start_calls += 1
            assert chunk_frames >= 160
            return self.capture

        def record_chunk(self, frames: int) -> bytes:
            self.record_chunk_calls += 1
            return b"\x00\x00" * frames

        def stop_capture(self) -> None:
            self.capture.close()

    fake = FakeAudio()
    app.audio = fake
    app.bridge = None
    app.start_recording()
    deadline = time.monotonic() + 1.5
    while time.monotonic() < deadline and (app._record_thread is None or app._record_thread.is_alive()):
        time.sleep(0.01)
    assert fake.start_calls == 1
    assert fake.record_chunk_calls == 0
    assert fake.capture.reads >= 3
    assert fake.capture.closed is True
    assert app.amplitude > 0.05
    assert len(app._chunks) >= 3


def test_load_config_reads_capture_backend(monkeypatch):
    monkeypatch.setenv("AUDIO_CAPTURE_BACKEND", "arecord")
    config = load_config(demo=True, fullscreen=False)
    assert config.audio_capture_backend == "arecord"
    monkeypatch.setenv("AUDIO_CAPTURE_BACKEND", "nope")
    config = load_config(demo=True, fullscreen=False)
    assert config.audio_capture_backend == "auto"
