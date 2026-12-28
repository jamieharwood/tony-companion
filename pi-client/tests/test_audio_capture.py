from __future__ import annotations

import logging
import subprocess
import time
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest

from tony_companion.app import CompanionApp
from tony_companion.audio import AudioIO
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

    def query_devices(self):
        return []

    def query_hostapis(self):
        return []


@pytest.fixture
def audio(monkeypatch) -> AudioIO:
    monkeypatch.setattr("tony_companion.audio.resolve_devices", lambda *_args, **_kwargs: (None, None))
    io = AudioIO(sample_rate=16000)
    io._sd = FakeSoundDevice()
    return io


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


def test_arecord_fallback_uses_one_continuous_process(monkeypatch):
    monkeypatch.setattr("tony_companion.audio.resolve_devices", lambda *_args, **_kwargs: (None, None))
    popen_calls: list[list[str]] = []
    reads: list[int] = []

    class FakeStdout:
        def read(self, size: int) -> bytes:
            reads.append(size)
            return _pcm_chunk(size // 2, amplitude=1200)

    class FakeProcess:
        def __init__(self) -> None:
            self.stdout = FakeStdout()
            self.terminated = False
            self.waited = False

        def terminate(self) -> None:
            self.terminated = True

        def wait(self, timeout=None) -> int:
            del timeout
            self.waited = True
            return 0

        def kill(self) -> None:
            self.terminated = True

        def poll(self):
            return 0 if self.terminated else None

    real_popen = subprocess.Popen

    def fake_popen(command, **kwargs):
        argv = list(command)
        if argv and argv[0] == "arecord":
            popen_calls.append(argv)
            return FakeProcess()
        return real_popen(command, **kwargs)

    monkeypatch.setattr("tony_companion.audio.shutil.which", lambda name: "/usr/bin/arecord" if name == "arecord" else None)
    monkeypatch.setattr("tony_companion.audio.subprocess.Popen", fake_popen)
    monkeypatch.setattr(
        "tony_companion.audio.subprocess.run",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("per-chunk arecord is not allowed")),
    )

    io = AudioIO(sample_rate=16000)
    io._sd = None
    capture = io.start_capture(400)
    chunks = [capture.read() for _ in range(4)]
    stats = capture.close()

    assert len(popen_calls) == 1
    command = popen_calls[0]
    assert command[0] == "arecord"
    assert "-t" in command and "raw" in command
    assert "-d" not in command
    assert reads == [800, 800, 800, 800]
    assert all(len(chunk) == 800 for chunk in chunks)
    assert stats.bytes == 3200
    assert stats.peak == 1200


def test_record_chunk_remains_available_for_wake_word(audio: AudioIO):
    chunk = audio.record_chunk(160)
    assert len(chunk) == 320
    assert audio._sd.rec_calls == 1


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
