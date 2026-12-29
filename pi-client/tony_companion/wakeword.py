"""Optional openWakeWord listener with a silent fallback."""

from __future__ import annotations

import logging
import math
import queue
import threading
from collections import deque
from typing import Any

import numpy as np

logger = logging.getLogger("tony.wakeword")

WAKE_FRAME_SAMPLES = 1280  # 80 ms at 16 kHz
WAKE_COOLDOWN_S = 0.8
WAKE_PREROLL_MS = 800


class WakeWordListener:
    def __init__(
        self,
        enabled: bool,
        model_name: str,
        threshold: float,
        inference_frames: int = 1,
        sample_rate: int = 16000,
        preroll_ms: int = WAKE_PREROLL_MS,
        model: Any | None = None,
    ) -> None:
        self.enabled = enabled
        self.model_name = model_name
        self.threshold = threshold
        self.inference_frames = max(1, int(inference_frames or 1))
        self.sample_rate = sample_rate
        self.preroll_ms = max(0, int(preroll_ms))
        self._model = model
        self.available = model is not None
        self._audio: Any = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._paused = threading.Event()
        self._idle = threading.Event()
        self._idle.set()
        self._detections: queue.Queue[float] = queue.Queue()
        self._hold_capture = False
        self._preroll_lock = threading.Lock()
        self._preroll: deque[bytes] = deque(maxlen=self._preroll_maxlen())
        self._handoff_preroll = b""
        if model is not None:
            self.available = True
        elif enabled:
            self._try_load()

    def _try_load(self) -> None:
        try:
            from openwakeword.model import Model
        except Exception as exc:  # noqa: BLE001
            logger.info("openWakeWord not installed; tap-to-talk only (%s)", exc)
            self.available = False
            return
        try:
            self._model = Model(
                wakeword_models=[self.model_name],
                inference_framework="onnx",
            )
            self.available = True
            logger.info("Loaded wake word model %s with ONNX", self.model_name)
            return
        except Exception as onnx_exc:  # noqa: BLE001
            logger.info("ONNX wake word load failed (%s); trying default framework", onnx_exc)
        try:
            self._model = Model(wakeword_models=[self.model_name])
            self.available = True
        except Exception as exc:  # noqa: BLE001
            logger.info("Unable to load wake word model %s: %s", self.model_name, exc)
            self.available = False

    def start(self, audio: Any) -> None:
        if not self.available or audio is None:
            return
        self._audio = audio
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._paused.clear()
        self._hold_capture = False
        self._clear_retained_audio()
        self._thread = threading.Thread(target=self._run, daemon=True, name="tony-wakeword")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._paused.set()
        self._hold_capture = False
        self._release_mic()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.5)
        self._thread = None
        self._idle.set()
        self._clear_retained_audio()

    def pause(self, *, release_mic: bool = False) -> None:
        self._paused.set()
        self._hold_capture = not release_mic
        self._drop_live_preroll()
        self._idle.wait(timeout=2.0)
        if release_mic:
            self._release_mic()

    def resume(self) -> None:
        if self._stop.is_set() or not self.available:
            return
        if not self._paused.is_set():
            return
        self._hold_capture = False
        self._paused.clear()
        self._reset_model()

    def poll_detection(self) -> bool:
        try:
            self._detections.get_nowait()
        except queue.Empty:
            return False
        return True

    def take_preroll(self) -> bytes:
        with self._preroll_lock:
            data = self._handoff_preroll
            self._handoff_preroll = b""
            if not data and self._preroll:
                data = b"".join(self._preroll)
            self._preroll.clear()
            return data

    def preroll_bytes(self) -> int:
        with self._preroll_lock:
            return sum(len(chunk) for chunk in self._preroll) + len(self._handoff_preroll)

    def preroll_limit_bytes(self) -> int:
        frames = self._preroll_maxlen() * WAKE_FRAME_SAMPLES
        return frames * 2

    def heard(self, pcm16: bytes) -> bool:
        detected, _score = self._score_pcm(pcm16)
        return detected

    def _run(self) -> None:
        pending: list[bytes] = []
        while not self._stop.is_set():
            if self._paused.is_set():
                pending.clear()
                self._drop_live_preroll()
                if not self._hold_capture:
                    self._release_mic()
                self._idle.set()
                self._stop.wait(0.02)
                continue
            self._idle.clear()
            try:
                capture = self._ensure_capture()
                if capture is None:
                    self._idle.set()
                    self._stop.wait(0.05)
                    continue
                chunk = capture.read(WAKE_FRAME_SAMPLES)
                if self._paused.is_set() or self._stop.is_set():
                    continue
                self._remember_preroll(chunk)
                pending.append(chunk)
                if len(pending) < self.inference_frames:
                    continue
                pcm = b"".join(pending)
                pending.clear()
                detected, score = self._score_pcm(pcm)
                logger.debug(
                    "wake score=%.3f threshold=%.3f model=%s",
                    score,
                    self.threshold,
                    self.model_name,
                )
                if detected:
                    self._snapshot_preroll()
                    self._reset_model()
                    self._hold_capture = True
                    self._paused.set()
                    self._detections.put(score)
                    logger.info("Wake word detected (score=%.3f)", score)
            except Exception:  # noqa: BLE001
                logger.exception("Wake word loop failed")
                self._release_mic()
                self._stop.wait(0.1)
            finally:
                if self._paused.is_set() or self._stop.is_set():
                    self._idle.set()
        if not self._hold_capture:
            self._release_mic()
        self._idle.set()

    def _ensure_capture(self) -> Any:
        audio = self._audio
        if audio is None:
            return None
        active = audio.active_capture() if hasattr(audio, "active_capture") else None
        if active is not None:
            return active
        return audio.start_capture(WAKE_FRAME_SAMPLES)

    def _release_mic(self) -> None:
        audio = self._audio
        if audio is None:
            return
        active = audio.active_capture() if hasattr(audio, "active_capture") else None
        if active is None:
            return
        try:
            audio.stop_capture()
        except Exception:  # noqa: BLE001
            try:
                active.close()
            except Exception:  # noqa: BLE001
                pass

    def _score_pcm(self, pcm16: bytes) -> tuple[bool, float]:
        if not self.available or self._model is None or not pcm16:
            return False, 0.0
        audio = np.frombuffer(pcm16, dtype=np.int16)
        try:
            scores = self._model.predict(audio)
        except Exception:  # noqa: BLE001
            return False, 0.0
        if not isinstance(scores, dict) or not scores:
            return False, 0.0
        score = max(float(value) for value in scores.values())
        return score >= self.threshold, score

    def _preroll_maxlen(self) -> int:
        if self.preroll_ms <= 0 or self.sample_rate <= 0:
            return 1
        frame_ms = (WAKE_FRAME_SAMPLES / float(self.sample_rate)) * 1000.0
        if frame_ms <= 0:
            return 1
        return max(1, int(math.ceil(self.preroll_ms / frame_ms)))

    def _remember_preroll(self, chunk: bytes) -> None:
        if not chunk:
            return
        with self._preroll_lock:
            if self._paused.is_set() or self._stop.is_set():
                return
            self._preroll.append(chunk)

    def _snapshot_preroll(self) -> None:
        with self._preroll_lock:
            self._handoff_preroll = b"".join(self._preroll)
            self._preroll.clear()

    def _drop_live_preroll(self) -> None:
        with self._preroll_lock:
            self._preroll.clear()

    def _clear_retained_audio(self) -> None:
        with self._preroll_lock:
            self._preroll.clear()
            self._handoff_preroll = b""

    def _reset_model(self) -> None:
        reset = getattr(self._model, "reset", None)
        if not callable(reset):
            return
        try:
            reset()
        except Exception:  # noqa: BLE001
            logger.debug("Wake word model reset failed", exc_info=True)
