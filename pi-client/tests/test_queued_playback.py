from __future__ import annotations

import time
from pathlib import Path

from tony_companion.app import CompanionApp
from tony_companion.config import load_config


def _app(tmp_path: Path, monkeypatch) -> CompanionApp:
    monkeypatch.setenv("STATE_PATH", str(tmp_path / "state.json"))
    config = load_config(demo=True, fullscreen=False)
    config.state_path = tmp_path / "state.json"
    return CompanionApp(config)


def _chunk(text: str, *, index: int, count: int, final: bool, frames: int = 2) -> dict:
    return {
        "type": "reply",
        "text": text,
        "reply_text": "The lamp is on. The room is warm.",
        "mood": "happy",
        "envelope": [0.4] * frames,
        "audio_b64": "",
        "chunk_index": index,
        "chunk_count": count,
        "final": final,
    }


def test_single_chunk_reply_still_returns_to_idle(tmp_path: Path, monkeypatch):
    app = _app(tmp_path, monkeypatch)
    app._handle_reply(
        {
            "type": "reply",
            "text": "Lamp is on.",
            "mood": "happy",
            "envelope": [0.3, 0.5],
            "audio_b64": "",
        }
    )
    assert app.state == "speaking"
    assert app.caption == "Lamp is on."
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline and app.state == "speaking":
        time.sleep(0.02)
    assert app.state == "idle"


def test_queued_chunks_play_back_to_back_and_stay_speaking(tmp_path: Path, monkeypatch):
    app = _app(tmp_path, monkeypatch)
    played: list[str] = []
    original = app._begin_speech_chunk

    def tracking(chunk):
        played.append(chunk["text"])
        original(chunk)

    app._begin_speech_chunk = tracking  # type: ignore[method-assign]
    app._handle_reply(_chunk("The lamp is on.", index=0, count=2, final=False, frames=2))
    assert app.state == "speaking"
    assert app.caption == "The lamp is on. The room is warm."
    app._handle_reply(_chunk("The room is warm.", index=1, count=2, final=True, frames=2))
    assert app.state == "speaking"

    deadline = time.monotonic() + 1.5
    while time.monotonic() < deadline and app.state == "speaking":
        time.sleep(0.02)
    assert played == ["The lamp is on.", "The room is warm."]
    assert app.state == "idle"


def test_avatar_stays_speaking_while_waiting_for_next_chunk(tmp_path: Path, monkeypatch):
    app = _app(tmp_path, monkeypatch)
    app._handle_reply(_chunk("The lamp is on.", index=0, count=2, final=False, frames=1))
    deadline = time.monotonic() + 0.6
    while time.monotonic() < deadline:
        if not app._speech_playing and app.state == "speaking":
            break
        time.sleep(0.02)
    assert app.state == "speaking"
    app._handle_reply(_chunk("The room is warm.", index=1, count=2, final=True, frames=1))
    deadline = time.monotonic() + 1.0
    while time.monotonic() < deadline and app.state == "speaking":
        time.sleep(0.02)
    assert app.state == "idle"
