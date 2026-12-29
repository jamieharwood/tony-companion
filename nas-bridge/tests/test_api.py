from __future__ import annotations

import threading
import time


from fastapi.testclient import TestClient

from app.audio import sine_pcm16, wav_bytes_from_pcm16
from app.main import create_app
from app.stt import FakeSTT
from app.tts import FakeTTS
from tests.conftest import make_settings


def _complete_pending(client, reply="Lamp is on.", mood="happy", timeout=2.5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        turns = client.get("/api/turns").json()["turns"]
        waiting = [turn for turn in turns if turn["status"] == "waiting"]
        if waiting:
            response = client.post(
                "/api/reply",
                json={"request_id": waiting[0]["request_id"], "reply": reply, "mood": mood},
            )
            return response
        time.sleep(0.02)
    raise AssertionError("No pending turn appeared")


def test_health_reports_engines_and_clients(client):
    payload = client.get("/health").json()
    assert payload["status"] == "ok"
    assert payload["pi_clients"] == 0
    assert payload["stt_engine"] == "fake"
    assert payload["tts_engine"] == "fake"


def test_debug_console_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Test Spoken Turn" in response.text
    assert "Jarvis Voice Bridge" in response.text


def test_debug_console_uses_assistant_name_jarvis():
    app = create_app(
        settings=make_settings(assistant_name="Jarvis"),
        stt=FakeSTT("Turn on the desk lamp."),
        tts=FakeTTS(),
        webhook_poster=lambda *args, **kwargs: None,
    )
    with TestClient(app) as client:
        response = client.get("/")
        assert response.status_code == 200
        assert "Jarvis Voice Bridge" in response.text
        assert "Sends a transcript to Jarvis without a microphone." in response.text
        assert "Hello Jarvis, what's on my desk today?" in response.text
        assert "Waiting for Jarvis…" in response.text
        assert "Tony Voice Bridge" not in response.text
        assert app.title == "Jarvis Desk Companion Bridge"


def test_http_transcript_turn_roundtrip(client, captured_webhooks):
    worker = threading.Thread(target=_complete_pending, args=(client,))
    worker.start()
    response = client.post("/api/utterance", json={"transcript": "Please light the desk."})
    worker.join(timeout=3)
    assert response.status_code == 200
    body = response.json()
    assert body["transcript"] == "Please light the desk."
    assert body["reply"] == "Lamp is on."
    assert body["mood"] == "happy"
    assert captured_webhooks
    assert captured_webhooks[0]["transcript"] == "Please light the desk."


def test_http_wav_upload_uses_stt(client):
    wav = wav_bytes_from_pcm16(sine_pcm16(0.3), 16000)
    worker = threading.Thread(target=_complete_pending, args=(client,), kwargs={"reply": "Heard you."})
    worker.start()
    response = client.post("/api/utterance", content=wav, headers={"Content-Type": "audio/wav"})
    worker.join(timeout=3)
    assert response.status_code == 200
    assert response.json()["transcript"] == "Turn on the desk lamp."
    assert response.json()["reply"] == "Heard you."


def test_reply_rejects_bad_mood(client):
    response = client.post(
        "/api/reply",
        json={"request_id": "broadcast", "reply": "Hello", "mood": "sleepy"},
    )
    assert response.status_code == 400


def test_unmatched_reply_broadcasts(client):
    with client.websocket_connect("/ws") as websocket:
        hello = websocket.receive_json()
        assert hello["state"] == "idle"
        response = client.post(
            "/api/reply",
            json={"request_id": "broadcast", "reply": "Desk is ready.", "mood": "neutral"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "broadcast"
        speaking = websocket.receive_json()
        reply = websocket.receive_json()
        assert speaking["type"] == "state"
        assert reply["type"] == "reply"
        assert reply["text"] == "Desk is ready."
        assert reply["audio_b64"]
        assert reply["envelope"]
        assert client.get("/health").json()["pi_clients"] == 1


def test_websocket_utterance_flow(client, captured_webhooks):
    pcm = sine_pcm16(0.35)
    with client.websocket_connect("/ws") as websocket:
        assert websocket.receive_json()["state"] == "idle"
        websocket.send_json({"type": "ping"})
        assert websocket.receive_json()["type"] == "pong"
        websocket.send_json({"type": "start_utterance"})
        assert websocket.receive_json()["state"] == "listening"
        websocket.send_bytes(pcm)
        websocket.send_json({"type": "end_utterance"})

        states = []
        transcript = None
        request_id = None
        deadline = time.time() + 2.5
        while time.time() < deadline and request_id is None:
            message = websocket.receive_json()
            if message.get("type") == "state":
                states.append(message["state"])
            elif message.get("type") == "transcript":
                transcript = message["text"]
                request_id = message["request_id"]
        assert "thinking" in states
        assert transcript == "Turn on the desk lamp."
        assert captured_webhooks[0]["request_id"] == request_id

        reply = client.post(
            "/api/reply",
            json={"request_id": request_id, "reply": "Lamp is on.", "mood": "happy"},
        )
        assert reply.json()["status"] == "matched"

        speaking = websocket.receive_json()
        payload = websocket.receive_json()
        idle = websocket.receive_json()
        assert speaking["state"] == "speaking"
        assert payload["type"] == "reply"
        assert payload["text"] == "Lamp is on."
        assert payload["mood"] == "happy"
        assert payload["sample_rate"] > 0
        assert max(payload["envelope"]) <= 1.0
        assert idle["state"] == "idle"


def test_websocket_cancel_returns_idle(client):
    with client.websocket_connect("/ws") as websocket:
        websocket.receive_json()
        websocket.send_json({"type": "start_utterance"})
        assert websocket.receive_json()["state"] == "listening"
        websocket.send_json({"type": "cancel"})
        assert websocket.receive_json()["state"] == "idle"
