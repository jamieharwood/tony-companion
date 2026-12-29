"""Main desk companion loop. Avatar FPS defaults to 30 on the Pi 3."""

from __future__ import annotations

import argparse
import base64
import logging
import os
import threading
import time
from typing import Any

import pygame

from tony_companion.audio import AudioIO, decode_wav, pcm16_rms_envelope, query_speaker_muted, set_speaker_mute
from tony_companion.config import load_config
from tony_companion.persist import load_style, save_style
from tony_companion.ui.display import (
    finger_to_native,
    native_to_logical,
    resolve_rotation,
)
from tony_companion.ui.layout import HEIGHT, WIDTH, hit_test
from tony_companion.ui.scene import Scene
from tony_companion.vad import VoiceActivityDetector
from tony_companion.wakeword import WAKE_COOLDOWN_S, WakeWordListener
from tony_companion.ws_client import BridgeClient

logger = logging.getLogger("tony.client")


class CompanionApp:
    def __init__(self, config) -> None:
        self.config = config
        self.state = "idle"
        self.mood = "neutral"
        self.caption = ""
        self.muted = False
        self.speaker_muted = query_speaker_muted()
        self.connected = False
        self.recording = False
        self.amplitude = 0.0
        self.envelope: list[float] = []
        self.envelope_started = 0.0
        self.running = True
        style = load_style(config.state_path, config.avatar_style)
        self.scene = Scene(
            style,
            assistant_name=config.assistant_name,
            animation_level=config.animation_level,
        )
        self.audio = None if config.demo else AudioIO(
            sample_rate=config.sample_rate,
            input_device=config.audio_input_device,
            output_device=config.audio_output_device,
            capture_backend=config.audio_capture_backend,
        )
        self.vad = VoiceActivityDetector(
            sample_rate=config.sample_rate,
            rms_threshold=config.vad_rms_threshold,
            silence_ms=config.vad_silence_ms,
            min_speech_ms=config.vad_min_speech_ms,
            max_utterance_ms=config.vad_max_utterance_ms,
        )
        self.wake = WakeWordListener(
            enabled=config.wake_word_enabled and not config.demo,
            model_name=config.wake_word_model,
            threshold=config.wake_word_threshold,
            inference_frames=config.wake_word_inference_frames,
            sample_rate=config.sample_rate,
        )
        self.bridge = None if config.demo else BridgeClient(config.ws_url, config.websocket_headers())
        self._record_thread: threading.Thread | None = None
        self._play_thread: threading.Thread | None = None
        self._chunks: list[bytes] = []
        self._utterance_bytes = 0
        self._utterance_cap = 0
        self._speech_queue: list[dict[str, Any]] = []
        self._speech_playing = False
        self._speech_final = False
        self._speech_lock = threading.Lock()
        self._speech_generation = 0
        self._wake_cooldown_until = 0.0

    def start_recording(self, *, from_wake: bool = False) -> None:
        if self.muted or self.recording or self.state in {"thinking", "speaking"}:
            return
        preroll = b""
        if from_wake and self.wake.available:
            preroll = self.wake.take_preroll()
        elif self.wake.available:
            self.wake.take_preroll()
        self._pause_wake_word(release_mic=False)
        self.recording = True
        self.state = "listening"
        self.caption = "Listening…"
        self._chunks = []
        self._utterance_bytes = 0
        self._utterance_cap = self._utterance_byte_cap(preroll_bytes=len(preroll) if from_wake else 0)
        self.vad.reset()
        self._reset_capture_stats()
        if self.bridge:
            self.bridge.send_json({"type": "start_utterance"})
        if preroll:
            if not self._append_utterance_audio(preroll, feed_vad=False):
                self.stop_recording(send=True)
                return
            # Keep wake-word speech for end-of-speech, but start the VAD clock
            # at the detection point so Talk and wake turns share the same max.
            self.vad.feed(preroll)
            self.vad.elapsed_ms = 0.0
        if self.config.demo:
            return
        self._record_thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._record_thread.start()

    def stop_recording(self, send: bool = True) -> None:
        if not self.recording:
            return
        self.recording = False
        if self.audio is not None:
            self.audio.stop_capture()
        if self.bridge:
            if send:
                self.bridge.send_json({"type": "end_utterance"})
                self.state = "thinking"
                self.caption = f"{self.config.assistant_name} is thinking…"
            else:
                self.bridge.send_json({"type": "cancel"})
                self.state = "idle"
                self.caption = ""
        elif self.config.demo and send:
            self._demo_reply()

    def toggle_talk(self) -> None:
        if self.recording:
            self.stop_recording(send=True)
        else:
            self.start_recording()

    def toggle_speaker_mute(self) -> None:
        self.speaker_muted = not self.speaker_muted
        set_speaker_mute(self.speaker_muted)
        if self.speaker_muted:
            if self.audio:
                self.audio.stop_playback()
            if self.state == "speaking":
                self._clear_speech_queue()
                self._finish_speaking()

    def handle_tap(self, x: int, y: int) -> str | None:
        target = hit_test(x, y)
        if target == "mute":
            self.muted = not self.muted
            if self.muted and self.recording:
                self.stop_recording(send=False)
            self._sync_wake_word()
        elif target == "speaker_mute":
            self.toggle_speaker_mute()
        elif target == "style":
            style = self.scene.toggle_style()
            save_style(self.config.state_path, style)
        elif target in {"talk", "avatar"}:
            self.toggle_talk()
        return target

    def pump_bridge(self) -> None:
        if not self.bridge:
            return
        for message in self.bridge.poll():
            kind = message.get("type")
            if kind == "connection":
                self.connected = bool(message.get("connected"))
            elif kind == "state":
                new_state = str(message.get("state") or self.state)
                if new_state == "idle" and self._speech_active():
                    if message.get("mood"):
                        self.mood = str(message["mood"])
                    continue
                self.state = new_state
                if message.get("mood"):
                    self.mood = str(message["mood"])
                if message.get("message") and self.state == "error":
                    self.caption = str(message["message"])
            elif kind == "transcript":
                self.caption = str(message.get("text") or "")
            elif kind == "reply":
                self._handle_reply(message)

    def update(self, dt: float) -> None:
        self.scene.update(dt, state=self.state, amplitude=self.amplitude, mood=self.mood)
        self.pump_bridge()
        self.poll_wake_word()
        if self.state == "speaking" and self.envelope:
            elapsed = time.monotonic() - self.envelope_started
            index = int(elapsed * 30)
            if 0 <= index < len(self.envelope):
                self.amplitude = self.envelope[index]
            else:
                self.amplitude = 0.0
        elif self.state != "speaking" and self.state != "listening" and not self.recording:
            self.amplitude *= 0.85

    def render(self, surface) -> None:
        self.scene.render(
            surface,
            state=self.state,
            mood=self.mood,
            amplitude=self.amplitude,
            envelope=self.envelope,
            muted=self.muted,
            connected=self.connected or self.config.demo,
            caption=self.caption,
            recording=self.recording,
            speaker_muted=self.speaker_muted,
        )

    def _capture_loop(self) -> None:
        assert self.audio is not None
        frames = max(160, self.config.sample_rate // 20)
        capture = None
        try:
            capture = self.audio.active_capture() if hasattr(self.audio, "active_capture") else None
            if capture is None:
                capture = self.audio.start_capture(frames)
            while self.recording and self.running:
                chunk = capture.read(frames)
                self.amplitude = min(1.0, max(0.0, capture.last_rms))
                if not self._append_utterance_audio(chunk, feed_vad=True):
                    self.stop_recording(send=True)
                    break
                if self.vad.elapsed_ms >= self.vad.max_utterance_ms:
                    self.stop_recording(send=True)
                    break
        except Exception:
            logger.exception("Capture loop failed")
        finally:
            if self.audio is not None:
                self.audio.stop_capture()
            elif capture is not None:
                capture.close()

    def _speech_active(self) -> bool:
        with self._speech_lock:
            return self._speech_playing or bool(self._speech_queue) or (
                self.state == "speaking" and not self._speech_final
            )

    def _normalize_reply_chunk(self, message: dict[str, Any]) -> dict[str, Any]:
        chunk_count = int(message.get("chunk_count") or 1)
        chunk_index = int(message.get("chunk_index") or 0)
        if "final" in message:
            final = bool(message.get("final"))
        else:
            final = chunk_count <= 1 or chunk_index >= chunk_count - 1
        audio_b64 = message.get("audio_b64") or ""
        wav_bytes = base64.b64decode(audio_b64) if audio_b64 else b""
        envelope = list(message.get("envelope") or [])
        if wav_bytes and not envelope:
            samples, sample_rate = decode_wav(wav_bytes)
            pcm = (samples * 32767.0).astype("int16").tobytes()
            envelope = pcm16_rms_envelope(pcm, sample_rate)
        return {
            "text": str(message.get("text") or ""),
            "reply_text": str(message.get("reply_text") or message.get("text") or ""),
            "mood": str(message.get("mood") or "neutral"),
            "envelope": envelope or [0.0],
            "wav_bytes": wav_bytes,
            "final": final,
        }

    def _handle_reply(self, message: dict[str, Any]) -> None:
        chunk = self._normalize_reply_chunk(message)
        with self._speech_lock:
            self.caption = chunk["reply_text"] or chunk["text"]
            self.mood = chunk["mood"]
            self.state = "speaking"
            if chunk["final"]:
                self._speech_final = True
            self._speech_queue.append(chunk)
            should_start = not self._speech_playing
            if should_start:
                self._speech_playing = True
        if should_start:
            self._play_next_speech_chunk()

    def _play_next_speech_chunk(self) -> None:
        with self._speech_lock:
            if not self._speech_queue:
                self._speech_playing = False
                finished = self._speech_final
            else:
                chunk = self._speech_queue.pop(0)
                finished = False
                self._speech_playing = True
        if finished:
            self._finish_speaking()
            return
        if not self._speech_playing:
            self.amplitude = 0.0
            return
        self._begin_speech_chunk(chunk)

    def _begin_speech_chunk(self, chunk: dict[str, Any]) -> None:
        self.envelope = list(chunk.get("envelope") or [0.0])
        self.envelope_started = time.monotonic()
        wav_bytes = chunk.get("wav_bytes") or b""
        generation = self._speech_generation
        if self.config.demo or not wav_bytes or self.speaker_muted:
            duration = len(self.envelope) / 30.0
            threading.Timer(duration, self._on_speech_chunk_finished, args=(generation,)).start()
            return
        self._play_thread = threading.Thread(
            target=self._play_wav,
            args=(wav_bytes, generation),
            daemon=True,
        )
        self._play_thread.start()

    def _play_wav(self, wav_bytes: bytes, generation: int) -> None:
        try:
            if self.speaker_muted:
                return
            if self.audio:
                self.audio.play_wav(wav_bytes)
        finally:
            self._on_speech_chunk_finished(generation)

    def _on_speech_chunk_finished(self, generation: int | None = None) -> None:
        if generation is not None and generation != self._speech_generation:
            return
        self._play_next_speech_chunk()

    def _clear_speech_queue(self) -> None:
        with self._speech_lock:
            self._speech_generation += 1
            self._speech_queue.clear()
            self._speech_playing = False
            self._speech_final = True

    def _finish_speaking(self) -> None:
        with self._speech_lock:
            self._speech_playing = False
            self._speech_queue.clear()
            self._speech_final = False
        self.state = "idle"
        self.amplitude = 0.0
        self._wake_cooldown_until = time.monotonic() + WAKE_COOLDOWN_S
        if not self.caption:
            self.caption = ""

    def _demo_reply(self) -> None:
        self.state = "thinking"
        self.caption = f"{self.config.assistant_name} is thinking…"

        def finish() -> None:
            time.sleep(0.6)
            envelope = [0.2, 0.6, 0.9, 0.5, 0.8, 0.3, 0.7, 0.4] * 8
            self._handle_reply(
                {
                    "text": f"Hello from {self.config.assistant_name}. The desk companion is ready.",
                    "mood": "happy",
                    "envelope": envelope,
                    "audio_b64": "",
                }
            )

        threading.Thread(target=finish, daemon=True).start()

    def run(self) -> None:
        flags = pygame.FULLSCREEN if self.config.fullscreen and not self.config.demo else 0
        pygame.init()
        pygame.display.set_caption(f"{self.config.assistant_name} Desk Companion")
        if flags:
            screen = pygame.display.set_mode((0, 0), flags)
        else:
            screen = pygame.display.set_mode((self.config.screen_width, self.config.screen_height), flags)
        native_width, native_height = screen.get_size()
        rotation = resolve_rotation(self.config.display_rotation, native_width, native_height)
        canvas = pygame.Surface((WIDTH, HEIGHT)).convert()
        clock = pygame.time.Clock()
        last_tick = time.monotonic()
        logger.info(
            "Display native=%sx%s rotation=%s logical=%sx%s",
            native_width,
            native_height,
            rotation,
            WIDTH,
            HEIGHT,
        )
        if self.bridge:
            self.bridge.start()
        self.start_wake_word()
        try:
            while self.running:
                clock.tick(self.config.target_fps)
                now = time.monotonic()
                dt = max(0.0, min(0.05, now - last_tick))
                last_tick = now
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        self.running = False
                    elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                        self.running = False
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        lx, ly = native_to_logical(
                            event.pos[0],
                            event.pos[1],
                            native_width,
                            native_height,
                            rotation,
                        )
                        self.handle_tap(lx, ly)
                    elif event.type == pygame.FINGERDOWN:
                        nx, ny = finger_to_native(event.x, event.y, native_width, native_height)
                        lx, ly = native_to_logical(nx, ny, native_width, native_height, rotation)
                        self.handle_tap(lx, ly)
                self.update(dt)
                self.render(canvas)
                self._present(screen, canvas, rotation)
                pygame.display.flip()
        finally:
            self.stop_wake_word()
            if self.bridge:
                self.bridge.stop()
            pygame.quit()

    def start_wake_word(self) -> None:
        if self.audio is None or not self.wake.available:
            return
        self.wake.start(self.audio)
        self._sync_wake_word()

    def stop_wake_word(self) -> None:
        self.wake.stop()

    def poll_wake_word(self) -> None:
        detected = False
        while self.wake.poll_detection():
            detected = True
        if detected and self._can_accept_wake():
            self.start_recording(from_wake=True)
            return
        self._sync_wake_word()

    def _can_accept_wake(self) -> bool:
        if not self.wake.available or self.muted or self.recording or self.audio is None:
            return False
        if self.state != "idle" or self._speech_active():
            return False
        return time.monotonic() >= self._wake_cooldown_until

    def _pause_wake_word(self, *, release_mic: bool) -> None:
        if self.wake.available:
            self.wake.pause(release_mic=release_mic)

    def _utterance_byte_cap(self, *, preroll_bytes: int = 0) -> int:
        max_ms = max(0, int(self.config.vad_max_utterance_ms))
        max_bytes = int(self.config.sample_rate * 2 * max_ms / 1000.0)
        return max(0, max_bytes) + max(0, int(preroll_bytes))

    def _reset_capture_stats(self) -> None:
        if self.audio is None:
            return
        capture = self.audio.active_capture() if hasattr(self.audio, "active_capture") else None
        reset = getattr(capture, "reset_stats", None)
        if callable(reset):
            reset()

    def _append_utterance_audio(self, chunk: bytes, *, feed_vad: bool) -> bool:
        """Keep, send, and VAD-feed one chunk. Return False when the hard cap is hit."""
        if not chunk:
            return True
        cap = self._utterance_cap
        remaining = cap - self._utterance_bytes if cap > 0 else len(chunk)
        truncated = False
        if cap > 0 and remaining <= 0:
            logger.warning(
                "Utterance exceeded max length (%s bytes); truncating and stopping",
                cap,
            )
            return False
        if cap > 0 and len(chunk) > remaining:
            even = remaining - (remaining % 2)
            logger.warning(
                "Utterance exceeded max length (%s bytes); truncating chunk from %s to %s bytes",
                cap,
                len(chunk),
                even,
            )
            chunk = chunk[:even]
            truncated = True
            if not chunk:
                return False
        self._chunks.append(chunk)
        self._utterance_bytes += len(chunk)
        if self.bridge:
            self.bridge.send_bytes(chunk)
        if feed_vad:
            decision = self.vad.feed(chunk)
            if decision in {"stop", "timeout"}:
                return False
        if truncated or (cap > 0 and self._utterance_bytes >= cap):
            if not truncated:
                logger.warning(
                    "Utterance reached max length (%s bytes); stopping",
                    cap,
                )
            return False
        return True

    def _sync_wake_word(self) -> None:
        if not self.wake.available or self.audio is None:
            return
        if self._can_accept_wake():
            self.wake.resume()
            return
        self._pause_wake_word(release_mic=not self.recording)

    def _present(self, screen, canvas, rotation: int) -> None:
        if rotation == 0:
            screen.blit(canvas, (0, 0))
            return
        rotated = pygame.transform.rotate(canvas, -rotation)
        screen.blit(rotated, (0, 0))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    assistant_name = load_config(demo=True, fullscreen=False).assistant_name
    parser = argparse.ArgumentParser(description=f"{assistant_name} Desk Companion Pi client")
    parser.add_argument("--fullscreen", action="store_true", help="Fullscreen 800×480 (default on Pi)")
    parser.add_argument("--windowed", action="store_true", help="Windowed desktop preview")
    parser.add_argument("--demo", action="store_true", help="Run without mic, speaker, or bridge")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = parse_args(argv)
    fullscreen = True
    if args.windowed or args.demo:
        fullscreen = False
    if args.fullscreen:
        fullscreen = True
    if not args.windowed and not args.demo and not args.fullscreen:
        fullscreen = os.environ.get("FULLSCREEN", "true").lower() not in {"0", "false", "no"}
    config = load_config(demo=args.demo, fullscreen=fullscreen)
    CompanionApp(config).run()
