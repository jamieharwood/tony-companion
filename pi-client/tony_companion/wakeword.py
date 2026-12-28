"""Optional openWakeWord listener with a silent fallback."""

from __future__ import annotations

import logging

import numpy as np

logger = logging.getLogger("tony.wakeword")


class WakeWordListener:
    def __init__(self, enabled: bool, model_name: str, threshold: float) -> None:
        self.enabled = enabled
        self.model_name = model_name
        self.threshold = threshold
        self._model = None
        self.available = False
        if enabled:
            self._try_load()

    def _try_load(self) -> None:
        try:
            from openwakeword.model import Model
        except Exception as exc:  # noqa: BLE001
            logger.info("openWakeWord not installed; tap-to-talk only (%s)", exc)
            self.available = False
            return
        try:
            self._model = Model(wakeword_models=[self.model_name])
            self.available = True
        except Exception as exc:  # noqa: BLE001
            logger.info("Unable to load wake word model %s: %s", self.model_name, exc)
            self.available = False

    def heard(self, pcm16: bytes) -> bool:
        if not self.available or self._model is None or not pcm16:
            return False
        audio = np.frombuffer(pcm16, dtype=np.int16)
        try:
            scores = self._model.predict(audio)
        except Exception:  # noqa: BLE001
            return False
        if isinstance(scores, dict):
            return any(float(value) >= self.threshold for value in scores.values())
        return False
