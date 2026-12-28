from __future__ import annotations

import base64
import io
import threading
import time
import wave
from pathlib import Path
from unittest.mock import MagicMock

from tony_companion.app import CompanionApp
from tony_companion.audio import query_speaker_muted, set_speaker_mute
from tony_companion.config import load_config


def _tiny_wav() -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16000)
        wav_file.writeframes(b"\x00\x00" * 160)
    return buffer.getvalue()


def _app(tmp_path: Path, monkeypatch, *, demo: bool = True) -> CompanionApp:
    monkeypatch.setenv("STATE_PATH", str(tmp_path / "state.json"))
    config = load_config(demo=demo, fullscreen=False)
    config.state_path = tmp_path / "state.json"
    return CompanionApp(config)


def test_toggle_speaker_mute_runs_wpctl(tmp_path: Path, monkeypatch):
    calls: list[list[str]] = []

    def fake_run(command, **_kwargs):
        calls.append(list(command))
        completed = MagicMock()
        completed.returncode = 0
        completed.stdout = "Volume: 0.40\n"
        return completed

    monkeypatch.setattr("tony_companion.audio.shutil.which", lambda name: "/usr/bin/wpctl" if name == "wpctl" else None)
    monkeypatch.setattr("tony_companion.audio.subprocess.run", fake_run)
    app = _app(tmp_path, monkeypatch)
    app.toggle_speaker_mute()
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline and not any(cmd[:2] == ["wpctl", "set-mute"] for cmd in calls):
        time.sleep(0.01)
    assert app.speaker_muted is True
    assert ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1"] in calls
    app.toggle_speaker_mute()
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline and ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"] not in calls:
        time.sleep(0.01)
    assert app.speaker_muted is False
    assert ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"] in calls


def test_wpctl_unavailable_is_ignored(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("tony_companion.audio.shutil.which", lambda _name: None)
    app = _app(tmp_path, monkeypatch)
    app.toggle_speaker_mute()
    assert app.speaker_muted is True
    assert query_speaker_muted() is False
    set_speaker_mute(True)


def test_startup_reads_wpctl_muted_flag(tmp_path: Path, monkeypatch):
    def fake_run(command, **_kwargs):
        completed = MagicMock()
        completed.returncode = 0
        completed.stdout = "Volume: 0.55 [MUTED]\n"
        return completed

    monkeypatch.setattr("tony_companion.audio.shutil.which", lambda name: "/usr/bin/wpctl" if name == "wpctl" else None)
    monkeypatch.setattr("tony_companion.audio.subprocess.run", fake_run)
    app = _app(tmp_path, monkeypatch)
    assert app.speaker_muted is True


def test_muted_reply_skips_playback_but_keeps_caption(tmp_path: Path, monkeypatch):
    app = _app(tmp_path, monkeypatch, demo=False)
    played: list[bytes] = []
    stopped = {"count": 0}

    class FakeAudio:
        def play_wav(self, wav_bytes: bytes) -> None:
            played.append(wav_bytes)

        def stop_playback(self) -> None:
            stopped["count"] += 1

    app.audio = FakeAudio()
    app.speaker_muted = True
    wav_bytes = _tiny_wav()
    app._handle_reply(
        {
            "text": "The desk lamp is on.",
            "mood": "happy",
            "envelope": [0.2, 0.8, 0.4],
            "audio_b64": base64.b64encode(wav_bytes).decode("ascii"),
        }
    )
    time.sleep(0.05)
    assert played == []
    assert app.caption == "The desk lamp is on."
    assert app.state in {"speaking", "idle"}
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline and app.state == "speaking":
        time.sleep(0.01)
    assert app.state == "idle"
    assert played == []


def test_muting_stops_current_playback(tmp_path: Path, monkeypatch):
    app = _app(tmp_path, monkeypatch, demo=False)
    started = threading.Event()
    released = threading.Event()
    stopped = {"count": 0}

    class FakeAudio:
        def play_wav(self, wav_bytes: bytes) -> None:
            started.set()
            released.wait(timeout=2.0)

        def stop_playback(self) -> None:
            stopped["count"] += 1
            released.set()

    app.audio = FakeAudio()
    wav_bytes = _tiny_wav()
    app._handle_reply(
        {
            "text": "Playing now.",
            "mood": "happy",
            "envelope": [0.3, 0.6, 0.9] * 10,
            "audio_b64": base64.b64encode(wav_bytes).decode("ascii"),
        }
    )
    assert started.wait(timeout=1.0)
    app.toggle_speaker_mute()
    assert app.speaker_muted is True
    assert stopped["count"] >= 1
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline and app.state == "speaking":
        time.sleep(0.01)
    assert app.state == "idle"
    assert app.caption == "Playing now."
