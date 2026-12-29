from __future__ import annotations

import threading
import time
from pathlib import Path

import numpy as np

from tony_companion.app import CompanionApp
from tony_companion.config import load_config
from tony_companion.ui.layout import TALK_RECT
from tony_companion.vad import chunk_rms
from tony_companion.wakeword import WAKE_FRAME_SAMPLES, WAKE_PREROLL_MS, WakeWordListener

SAMPLE_RATE = 16000
IDLE_HOURS = 2
IDLE_FRAMES = int(IDLE_HOURS * 3600 * SAMPLE_RATE / WAKE_FRAME_SAMPLES)


def _pcm_chunk(frames: int, amplitude: int = 2500) -> bytes:
    return np.full(frames, amplitude, dtype=np.int16).tobytes()


def _wait_until(predicate, timeout: float = 4.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


class CountingModel:
    def __init__(self, detect_after: int) -> None:
        self.detect_after = detect_after
        self.calls = 0
        self.reset_calls = 0
        self._lock = threading.Lock()

    def predict(self, _audio):
        with self._lock:
            self.calls += 1
            score = 0.97 if self.calls >= self.detect_after else 0.01
        return {"hey_jarvis": float(score)}

    def reset(self) -> None:
        self.reset_calls += 1


class CountingCapture:
    def __init__(self, frames: int = WAKE_FRAME_SAMPLES) -> None:
        self.frames = frames
        self.reads = 0
        self.closed = False
        self.last_rms = 0.0
        self.seq = 0
        self._lock = threading.Lock()
        self._cache: dict[tuple[int, int], bytes] = {}

    def read(self, frames: int | None = None) -> bytes:
        count = self.frames if frames is None else max(1, int(frames))
        with self._lock:
            if self.closed:
                return b"\x00\x00" * count
            self.reads += 1
            self.seq += 1
            marker = 1000 + (self.seq % 20000)
            key = (count, marker)
            chunk = self._cache.get(key)
            if chunk is None:
                chunk = _pcm_chunk(count, amplitude=marker)
                self._cache[key] = chunk
            self.last_rms = chunk_rms(chunk)
            return chunk

    def close(self):
        with self._lock:
            self.closed = True
        return None


class CountingAudio:
    def __init__(self) -> None:
        self.sample_rate = SAMPLE_RATE
        self.start_calls = 0
        self.stop_calls = 0
        self.capture: CountingCapture | None = None
        self._lock = threading.Lock()

    def start_capture(self, chunk_frames: int) -> CountingCapture:
        with self._lock:
            if self.capture is not None and not self.capture.closed:
                self.capture.close()
            self.start_calls += 1
            capture = CountingCapture(frames=chunk_frames)
            self.capture = capture
            return capture

    def active_capture(self) -> CountingCapture | None:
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

    def play_wav(self, _wav_bytes: bytes) -> None:
        return None

    def stop_playback(self) -> None:
        return None


class RecordingBridge:
    def __init__(self) -> None:
        self.messages: list[dict] = []
        self.chunks: list[bytes] = []

    def send_json(self, payload: dict) -> None:
        self.messages.append(payload)

    def send_bytes(self, payload: bytes) -> None:
        self.chunks.append(payload)

    def poll(self) -> list[dict]:
        return []


def _app(tmp_path: Path, monkeypatch, *, model: CountingModel, audio: CountingAudio) -> CompanionApp:
    monkeypatch.setenv("STATE_PATH", str(tmp_path / "state.json"))
    monkeypatch.setenv("WAKE_WORD_ENABLED", "true")
    config = load_config(demo=False, fullscreen=False)
    config.state_path = tmp_path / "state.json"
    config.wake_word_enabled = True
    config.vad_max_utterance_ms = 400
    config.vad_silence_ms = 5_000
    config.vad_min_speech_ms = 10_000
    app = CompanionApp(config)
    app.audio = audio
    app.bridge = RecordingBridge()
    app.wake = WakeWordListener(
        enabled=True,
        model_name="hey_jarvis",
        threshold=0.5,
        sample_rate=SAMPLE_RATE,
        model=model,
    )
    return app


def _utterance_bytes(app: CompanionApp) -> int:
    return sum(len(chunk) for chunk in app._chunks)


def _max_utterance_bytes(app: CompanionApp) -> int:
    return int(SAMPLE_RATE * 2 * app.config.vad_max_utterance_ms / 1000)


def test_wake_after_hours_of_idle_keeps_utterance_bounded(tmp_path: Path, monkeypatch):
    model = CountingModel(detect_after=IDLE_FRAMES)
    audio = CountingAudio()
    app = _app(tmp_path, monkeypatch, model=model, audio=audio)
    app.start_wake_word()
    try:
        def _poll_for_turn() -> bool:
            app.poll_wake_word()
            return app.recording or bool(app._chunks)

        assert _wait_until(_poll_for_turn, timeout=20.0)
        assert _wait_until(lambda: not app.recording, timeout=4.0)
        if app._record_thread is not None:
            app._record_thread.join(timeout=1.0)

        preroll_limit = app.wake.preroll_limit_bytes()
        utterance = _utterance_bytes(app)
        sent = sum(len(chunk) for chunk in app.bridge.chunks)
        idle_bytes = IDLE_FRAMES * WAKE_FRAME_SAMPLES * 2
        assert idle_bytes > 200_000_000
        assert utterance <= preroll_limit + _max_utterance_bytes(app)
        assert sent == utterance
        assert sent <= preroll_limit + _max_utterance_bytes(app)
        assert utterance < idle_bytes / 100
        assert utterance > _max_utterance_bytes(app)
        first = np.frombuffer(app._chunks[0], dtype=np.int16)
        assert int(first[0]) != 1001
    finally:
        app.recording = False
        app.stop_wake_word()
        if app._record_thread is not None:
            app._record_thread.join(timeout=1.0)


def test_listener_memory_stays_bounded_over_long_idle(tmp_path: Path, monkeypatch):
    model = CountingModel(detect_after=10**9)
    audio = CountingAudio()
    listener = WakeWordListener(
        enabled=True,
        model_name="hey_jarvis",
        threshold=0.5,
        sample_rate=SAMPLE_RATE,
        model=model,
    )
    listener.start(audio)
    try:
        target = min(IDLE_FRAMES, 20_000)
        assert _wait_until(lambda: model.calls >= target, timeout=15.0)
        assert listener.preroll_bytes() <= listener.preroll_limit_bytes()
        assert listener.preroll_limit_bytes() <= int(SAMPLE_RATE * 2 * (WAKE_PREROLL_MS + 80) / 1000)
        listener.pause(release_mic=True)
        assert listener.preroll_bytes() == 0
        assert audio.active_capture() is None
    finally:
        listener.stop()


def test_listener_drops_frames_while_recording_thinking_and_speaking(tmp_path: Path, monkeypatch):
    model = CountingModel(detect_after=8)
    audio = CountingAudio()
    app = _app(tmp_path, monkeypatch, model=model, audio=audio)
    app.start_wake_word()
    try:
        def _poll_for_turn() -> bool:
            app.poll_wake_word()
            return app.recording

        assert _wait_until(_poll_for_turn)
        assert app.wake.preroll_bytes() <= app.wake.preroll_limit_bytes()
        app.state = "thinking"
        app.recording = False
        app._sync_wake_word()
        time.sleep(0.05)
        assert app.wake.preroll_bytes() == 0
        app.state = "speaking"
        app._sync_wake_word()
        time.sleep(0.05)
        assert app.wake.preroll_bytes() == 0
    finally:
        app.recording = False
        app.stop_wake_word()
        if app._record_thread is not None:
            app._record_thread.join(timeout=1.0)


def test_wake_recording_honours_vad_silence_and_max(tmp_path: Path, monkeypatch):
    model = CountingModel(detect_after=6)
    audio = CountingAudio()
    app = _app(tmp_path, monkeypatch, model=model, audio=audio)
    app.config.vad_max_utterance_ms = 350
    app.vad.max_utterance_ms = 350
    app.start_wake_word()
    try:
        def _poll_for_turn() -> bool:
            app.poll_wake_word()
            return bool(app.recording or app._chunks)

        assert _wait_until(_poll_for_turn)
        assert _wait_until(lambda: not app.recording, timeout=3.0)
        if app._record_thread is not None:
            app._record_thread.join(timeout=1.0)
        utterance = _utterance_bytes(app)
        assert utterance <= app.wake.preroll_limit_bytes() + _max_utterance_bytes(app)
        assert app.bridge.messages[-1]["type"] == "end_utterance"
    finally:
        app.recording = False
        app.stop_wake_word()
        if app._record_thread is not None:
            app._record_thread.join(timeout=1.0)


def test_hard_cap_truncates_when_vad_does_not_stop(tmp_path: Path, monkeypatch, caplog):
    caplog.set_level("WARNING", logger="tony.client")
    model = CountingModel(detect_after=5)
    audio = CountingAudio()
    app = _app(tmp_path, monkeypatch, model=model, audio=audio)
    app.vad.feed = lambda _chunk: "continue"  # type: ignore[method-assign]
    app.vad.max_utterance_ms = 60_000
    app.start_wake_word()
    try:
        def _poll_for_turn() -> bool:
            app.poll_wake_word()
            return bool(app.recording or app._chunks)

        assert _wait_until(_poll_for_turn)
        assert _wait_until(lambda: not app.recording, timeout=3.0)
        if app._record_thread is not None:
            app._record_thread.join(timeout=1.0)
        utterance = _utterance_bytes(app)
        sent = sum(len(chunk) for chunk in app.bridge.chunks)
        cap = app.wake.preroll_limit_bytes() + _max_utterance_bytes(app)
        assert utterance <= cap
        assert sent <= cap
        assert any("max length" in record.message for record in caplog.records)
    finally:
        app.recording = False
        app.stop_wake_word()
        if app._record_thread is not None:
            app._record_thread.join(timeout=1.0)


def test_talk_button_recording_is_unaffected_by_wake_idle(tmp_path: Path, monkeypatch):
    model = CountingModel(detect_after=10**9)
    audio = CountingAudio()
    app = _app(tmp_path, monkeypatch, model=model, audio=audio)
    app.start_wake_word()
    try:
        assert _wait_until(lambda: model.calls >= 40)
        idle_seq = audio.capture.seq if audio.capture is not None else 0
        talk_x, talk_y, talk_w, talk_h = TALK_RECT
        assert app.handle_tap(talk_x + talk_w // 2, talk_y + talk_h // 2) == "talk"
        assert app.recording is True
        assert _wait_until(lambda: not app.recording, timeout=3.0)
        if app._record_thread is not None:
            app._record_thread.join(timeout=1.0)
        utterance = _utterance_bytes(app)
        sent = sum(len(chunk) for chunk in app.bridge.chunks)
        assert utterance <= _max_utterance_bytes(app)
        assert sent == utterance
        assert utterance > 0
        first = np.frombuffer(app._chunks[0], dtype=np.int16)
        assert int(first[0]) != 1001
        assert idle_seq >= 40
        assert app.wake.preroll_bytes() == 0
        assert utterance <= _max_utterance_bytes(app)
    finally:
        app.recording = False
        app.stop_wake_word()
        if app._record_thread is not None:
            app._record_thread.join(timeout=1.0)
