from __future__ import annotations

import threading
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.stt import FakeSTT
from app.tts import FakeTTS


async def _noop_poster(*_args, **_kwargs):
    return None


class RecordingTTS(FakeTTS):
    def __init__(self) -> None:
        super().__init__()
        self.texts: list[str] = []

    def synthesize(self, text: str) -> tuple[bytes, int]:
        self.texts.append(text)
        return super().synthesize(text)


def _settings() -> Settings:
    return Settings(
        host="127.0.0.1",
        port=3016,
        tony_webhook_url="https://example.invalid/tony-webhook",
        tony_webhook_secret="test-secret",
        bridge_callback_token="",
        reply_timeout_seconds=3.0,
        stt_engine="fake",
        whisper_model="tiny.en",
        whisper_device="cpu",
        whisper_compute_type="int8",
        whisper_language="en",
        tts_engine="fake",
        piper_voice="en_GB-alan-medium",
        piper_speaker="",
        models_dir=Path("/tmp/tony-models"),
        recent_turns_limit=20,
    )


def _complete_pending(client, reply, mood="happy", timeout=2.5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        turns = client.get("/api/turns").json()["turns"]
        waiting = [turn for turn in turns if turn["status"] == "waiting"]
        if waiting:
            return client.post(
                "/api/reply",
                json={"request_id": waiting[0]["request_id"], "reply": reply, "mood": mood},
            )
        time.sleep(0.02)
    raise AssertionError("No pending turn appeared")


def _collect_until_idle(websocket, timeout=3.0):
    messages = []
    deadline = time.time() + timeout
    while time.time() < deadline:
        message = websocket.receive_json()
        messages.append(message)
        if message.get("type") == "state" and message.get("state") == "idle":
            return messages
    raise AssertionError(f"Timed out waiting for idle, got {messages}")


def test_single_sentence_reply_stays_one_chunk():
    tts = RecordingTTS()
    app = create_app(
        settings=_settings(),
        stt=FakeSTT("Turn on the desk lamp."),
        tts=tts,
        webhook_poster=_noop_poster,
    )
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as websocket:
            websocket.receive_json()
            websocket.send_json({"type": "start_utterance"})
            websocket.receive_json()
            websocket.send_bytes(b"\x00\x00" * 160)
            websocket.send_json({"type": "end_utterance"})
            request_id = None
            deadline = time.time() + 2.5
            while time.time() < deadline and request_id is None:
                message = websocket.receive_json()
                if message.get("type") == "transcript":
                    request_id = message["request_id"]
            worker = threading.Thread(
                target=_complete_pending,
                args=(client,),
                kwargs={"reply": "Lamp is on."},
            )
            worker.start()
            speaking = websocket.receive_json()
            payload = websocket.receive_json()
            idle = websocket.receive_json()
            worker.join(timeout=3)
    assert speaking["state"] == "speaking"
    assert payload["type"] == "reply"
    assert payload["text"] == "Lamp is on."
    assert payload["audio_b64"]
    assert payload["envelope"]
    assert idle["state"] == "idle"
    assert tts.texts == ["Lamp is on."]


def test_multi_sentence_reply_streams_chunks_in_order():
    tts = RecordingTTS()
    app = create_app(
        settings=_settings(),
        stt=FakeSTT("Turn on the desk lamp."),
        tts=tts,
        webhook_poster=_noop_poster,
    )
    reply = "The lamp is on. The room is warm. All done."
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as websocket:
            websocket.receive_json()
            websocket.send_json({"type": "start_utterance"})
            websocket.receive_json()
            websocket.send_bytes(b"\x00\x00" * 160)
            websocket.send_json({"type": "end_utterance"})
            request_id = None
            deadline = time.time() + 2.5
            while time.time() < deadline and request_id is None:
                message = websocket.receive_json()
                if message.get("type") == "transcript":
                    request_id = message["request_id"]
            worker = threading.Thread(
                target=_complete_pending,
                args=(client,),
                kwargs={"reply": reply},
            )
            worker.start()
            messages = _collect_until_idle(websocket)
            worker.join(timeout=3)

    replies = [message for message in messages if message.get("type") == "reply"]
    states = [message.get("state") for message in messages if message.get("type") == "state"]
    assert states[0] == "speaking"
    assert states[-1] == "idle"
    assert "idle" not in states[:-1]
    assert [chunk["text"] for chunk in replies] == [
        "The lamp is on.",
        "The room is warm.",
        "All done.",
    ]
    assert [chunk["chunk_index"] for chunk in replies] == [0, 1, 2]
    assert all(chunk["chunk_count"] == 3 for chunk in replies)
    assert [chunk["final"] for chunk in replies] == [False, False, True]
    assert all(chunk["audio_b64"] and chunk["envelope"] for chunk in replies)
    assert all(chunk["reply_text"] == reply for chunk in replies)
    assert tts.texts == ["The lamp is on.", "The room is warm.", "All done."]


def test_broadcast_multi_sentence_reply_streams_chunks():
    tts = RecordingTTS()
    app = create_app(
        settings=_settings(),
        stt=FakeSTT(),
        tts=tts,
        webhook_poster=_noop_poster,
    )
    reply = "Desk is ready. Sensors look good."
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as websocket:
            websocket.receive_json()
            response = client.post(
                "/api/reply",
                json={"request_id": "broadcast", "reply": reply, "mood": "neutral"},
            )
            assert response.status_code == 200
            speaking = websocket.receive_json()
            first = websocket.receive_json()
            second = websocket.receive_json()
    assert speaking["state"] == "speaking"
    assert first["type"] == "reply"
    assert first["text"] == "Desk is ready."
    assert first["chunk_index"] == 0
    assert first["final"] is False
    assert second["text"] == "Sensors look good."
    assert second["chunk_index"] == 1
    assert second["final"] is True
    assert tts.texts == ["Desk is ready.", "Sensors look good."]


def test_abbreviation_and_decimal_replies_are_not_split():
    tts = RecordingTTS()
    app = create_app(
        settings=_settings(),
        stt=FakeSTT(),
        tts=tts,
        webhook_poster=_noop_poster,
    )
    reply = "Dr. Smith reports 21.5 degrees."
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as websocket:
            websocket.receive_json()
            client.post(
                "/api/reply",
                json={"request_id": "broadcast", "reply": reply, "mood": "neutral"},
            )
            speaking = websocket.receive_json()
            payload = websocket.receive_json()
    assert speaking["state"] == "speaking"
    assert payload["type"] == "reply"
    assert payload["text"] == reply
    assert tts.texts == [reply]
