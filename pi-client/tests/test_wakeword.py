from __future__ import annotations

import logging
import sys
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np

from tony_companion.app import CompanionApp
from tony_companion.config import load_config
from tony_companion.ui.layout import TALK_RECT
from tony_companion.vad import chunk_rms
from tony_companion.wakeword import WakeWordListener

WAKE_FRAME_SAMPLES = 1280


def _pcm_chunk(frames: int, amplitude: int = 2500) -> bytes:
    return np.full(frames, amplitude, dtype=np.int16).tobytes()


class FakeModel:
    def __init__(self, scores: list[float] | None = None) -> None:
        self.scores = list(scores or [])
        self.frames: list[np.ndarray] = []
        self.reset_calls = 0
        self.predict_started = threading.Event()
        self._lock = threading.Lock()

    def predict(self, audio):
        array = np.asarray(audio)
        with self._lock:
            self.frames.append(array.copy())
            score = self.scores.pop(0) if self.scores else 0.01
        self.predict_started.set()
        return {"hey_jarvis": float(score)}

    def reset(self) -> None:
        self.reset_calls += 1


class FakeCapture:
    def __init__(self, *, delay_s: float = 0.0, frames: int = WAKE_FRAME_SAMPLES) -> None:
        self.delay_s = delay_s
        self.frames = frames
        self.reads = 0
        self.closed = False
        self.last_rms = 0.0
        self.read_started = threading.Event()
        self._lock = threading.Lock()

    def read(self, frames: int | None = None) -> bytes:
        count = self.frames if frames is None else max(1, int(frames))
        self.read_started.set()
        if self.delay_s:
            time.sleep(self.delay_s)
        with self._lock:
            if self.closed:
                return b"\x00\x00" * count
            self.reads += 1
            chunk = _pcm_chunk(count)
            self.last_rms = chunk_rms(chunk)
            return chunk

    def close(self):
        with self._lock:
            self.closed = True
        return MagicMock(bytes=self.reads * self.frames * 2, duration_s=0.0, rms=self.last_rms, peak=2500)


class FakeAudio:
    def __init__(self, *, delay_s: float = 0.0) -> None:
        self.sample_rate = 16000
        self.delay_s = delay_s
        self.start_calls = 0
        self.stop_calls = 0
        self.record_chunk_calls = 0
        self.capture: FakeCapture | None = None
        self.captures: list[FakeCapture] = []
        self._lock = threading.Lock()

    def start_capture(self, chunk_frames: int) -> FakeCapture:
        with self._lock:
            if self.capture is not None and not self.capture.closed:
                self.capture.close()
            self.start_calls += 1
            capture = FakeCapture(delay_s=self.delay_s, frames=chunk_frames)
            self.capture = capture
            self.captures.append(capture)
            return capture

    def active_capture(self) -> FakeCapture | None:
        capture = self.capture
        if capture is None or capture.closed:
            return None
        return capture

    def stop_capture(self) -> None:
        with self._lock:
            capture = self.capture
            self.capture = None
            self.stop_calls += 1
        if capture is not None:
            capture.close()

    def record_chunk(self, frames: int) -> bytes:
        self.record_chunk_calls += 1
        time.sleep(0.4)
        return _pcm_chunk(frames)

    def play_wav(self, _wav_bytes: bytes) -> None:
        return None

    def stop_playback(self) -> None:
        return None


def _wait_until(predicate, timeout: float = 1.5) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def _listener(model: FakeModel, audio: FakeAudio, **kwargs) -> WakeWordListener:
    listener = WakeWordListener(
        enabled=True,
        model_name=kwargs.get("model_name", "hey_jarvis"),
        threshold=kwargs.get("threshold", 0.5),
        inference_frames=kwargs.get("inference_frames", 1),
        sample_rate=16000,
        model=model,
    )
    listener.start(audio)
    return listener


def _app(tmp_path: Path, monkeypatch, *, model: FakeModel, audio: FakeAudio) -> CompanionApp:
    monkeypatch.setenv("STATE_PATH", str(tmp_path / "state.json"))
    monkeypatch.setenv("WAKE_WORD_ENABLED", "true")
    config = load_config(demo=False, fullscreen=False)
    config.state_path = tmp_path / "state.json"
    config.wake_word_enabled = True
    config.vad_max_utterance_ms = 60_000
    app = CompanionApp(config)
    app.audio = audio
    app.bridge = None
    app.wake = WakeWordListener(
        enabled=True,
        model_name="hey_jarvis",
        threshold=0.5,
        sample_rate=16000,
        model=model,
    )
    return app


def test_continuous_frames_reach_the_model():
    model = FakeModel()
    audio = FakeAudio()
    listener = _listener(model, audio)
    try:
        assert _wait_until(lambda: len(model.frames) >= 4)
        assert audio.start_calls == 1
        assert audio.record_chunk_calls == 0
        assert all(frame.size == WAKE_FRAME_SAMPLES for frame in model.frames)
        assert audio.captures[0].reads >= 4
        assert audio.captures[0].closed is False
    finally:
        listener.stop()


def test_render_loop_is_not_blocked_by_wake_capture(tmp_path: Path, monkeypatch):
    model = FakeModel()
    audio = FakeAudio(delay_s=0.25)
    app = _app(tmp_path, monkeypatch, model=model, audio=audio)
    app.start_wake_word()
    try:
        assert audio.captures[0].read_started.wait(timeout=1.0)
        started = time.monotonic()
        updates = 0
        while time.monotonic() - started < 0.2:
            tick = time.monotonic()
            app.update(0.016)
            app.poll_wake_word()
            assert time.monotonic() - tick < 0.05
            updates += 1
        assert updates >= 8
        assert audio.record_chunk_calls == 0
    finally:
        app.stop_wake_word()


def test_detection_triggers_a_turn_and_resets_the_model(tmp_path: Path, monkeypatch):
    model = FakeModel(scores=[0.01, 0.01, 0.97])
    audio = FakeAudio()
    app = _app(tmp_path, monkeypatch, model=model, audio=audio)
    app.start_wake_word()
    try:
        def _poll_for_turn() -> bool:
            app.poll_wake_word()
            return app.recording

        assert _wait_until(_poll_for_turn)
        assert app.state == "listening"
        assert model.reset_calls >= 1
        assert audio.record_chunk_calls == 0
        assert audio.start_calls >= 1
    finally:
        app.recording = False
        app.stop_wake_word()
        if app._record_thread is not None:
            app._record_thread.join(timeout=1.0)


def test_detection_is_suppressed_while_speaking(tmp_path: Path, monkeypatch):
    model = FakeModel(scores=[0.99] * 20)
    audio = FakeAudio()
    app = _app(tmp_path, monkeypatch, model=model, audio=audio)
    app.state = "speaking"
    app.start_wake_word()
    try:
        time.sleep(0.2)
        app.poll_wake_word()
        app.update(0.016)
        app.poll_wake_word()
        assert app.recording is False
        assert app.state == "speaking"
    finally:
        app.stop_wake_word()


def test_detection_is_suppressed_while_waiting_for_reply(tmp_path: Path, monkeypatch):
    model = FakeModel(scores=[0.99] * 20)
    audio = FakeAudio()
    app = _app(tmp_path, monkeypatch, model=model, audio=audio)
    app.state = "thinking"
    app.start_wake_word()
    try:
        time.sleep(0.2)
        app.poll_wake_word()
        assert app.recording is False
        assert app.state == "thinking"
    finally:
        app.stop_wake_word()


def test_talk_button_still_starts_recording_with_wake_listener(tmp_path: Path, monkeypatch):
    model = FakeModel()
    audio = FakeAudio()
    app = _app(tmp_path, monkeypatch, model=model, audio=audio)
    app.start_wake_word()
    try:
        assert _wait_until(lambda: audio.start_calls >= 1)
        talk_x, talk_y, talk_w, talk_h = TALK_RECT
        assert app.handle_tap(talk_x + talk_w // 2, talk_y + talk_h // 2) == "talk"
        assert app.recording is True
        assert app.state == "listening"
        assert audio.record_chunk_calls == 0
        assert app.handle_tap(400, 214) == "avatar"
        assert app.recording is False
    finally:
        app.recording = False
        app.stop_wake_word()
        if app._record_thread is not None:
            app._record_thread.join(timeout=1.0)


def test_wake_word_loads_onnx_and_custom_model_path(monkeypatch):
    captured: dict[str, object] = {}

    class DummyModel:
        def __init__(self, **kwargs) -> None:
            captured.update(kwargs)

        def predict(self, _audio):
            return {"custom": 0.0}

        def reset(self) -> None:
            return None

    fake_module = MagicMock()
    fake_module.Model = DummyModel
    monkeypatch.setitem(sys.modules, "openwakeword.model", fake_module)
    monkeypatch.setitem(sys.modules, "openwakeword", MagicMock())

    listener = WakeWordListener(
        enabled=True,
        model_name="/opt/tony/hey_tony.onnx",
        threshold=0.6,
        model=None,
    )
    assert listener.available is True
    assert captured["wakeword_models"] == ["/opt/tony/hey_tony.onnx"]
    assert captured["inference_framework"] == "onnx"


def test_debug_logs_wake_scores(caplog):
    caplog.set_level(logging.DEBUG, logger="tony.wakeword")
    model = FakeModel(scores=[0.12, 0.34])
    audio = FakeAudio()
    listener = _listener(model, audio)
    try:
        assert _wait_until(lambda: len(model.frames) >= 2)
        messages = " ".join(record.message for record in caplog.records)
        assert "0.12" in messages or "0.120" in messages
    finally:
        listener.stop()


def test_inference_frames_batches_model_calls():
    model = FakeModel()
    audio = FakeAudio()
    listener = _listener(model, audio, inference_frames=2)
    try:
        assert _wait_until(lambda: audio.captures[0].reads >= 4)
        assert _wait_until(lambda: len(model.frames) >= 2)
        assert all(frame.size == WAKE_FRAME_SAMPLES * 2 for frame in model.frames)
    finally:
        listener.stop()
