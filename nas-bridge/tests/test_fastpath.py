from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, load_settings
from app.fastpath import match_local_query, resolve_local_fastpath
from app.main import create_app
from app.stt import FakeSTT
from app.tts import FakeTTS


FROZEN = datetime(2026, 12, 28, 23, 24, tzinfo=ZoneInfo("Europe/London"))


def _settings(**overrides) -> Settings:
    values = dict(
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
        local_fastpath_enabled=True,
        local_timezone="Europe/London",
        ha_url="",
        ha_token="",
        ha_status_entity="",
        ha_battery_entity="",
        ha_temperature_entity="",
    )
    values.update(overrides)
    return Settings(**values)


def test_fastpath_defaults(monkeypatch):
    for name in (
        "LOCAL_FASTPATH_ENABLED",
        "LOCAL_TIMEZONE",
        "HA_URL",
        "HA_TOKEN",
        "HA_STATUS_ENTITY",
        "HA_BATTERY_ENTITY",
        "HA_TEMPERATURE_ENTITY",
    ):
        monkeypatch.delenv(name, raising=False)
    settings = load_settings()
    assert settings.local_fastpath_enabled is True
    assert settings.local_timezone == "Europe/London"
    assert settings.ha_url == ""
    assert settings.ha_token == ""


@pytest.mark.parametrize(
    "transcript,kind",
    [
        ("what time is it", "time"),
        ("What's the time?", "time"),
        ("what is the time", "time"),
        ("what's today's date", "date"),
        ("What is today's date?", "date"),
        ("what day is it", "date"),
        ("what day is today", "date"),
        ("what's the date", "date"),
    ],
)
def test_time_and_date_queries_match(transcript, kind):
    matched = match_local_query(transcript)
    assert matched is not None
    assert matched.kind == kind


@pytest.mark.parametrize(
    "transcript",
    [
        "what time is it in Tokyo",
        "turn on the desk lamp",
        "what's the weather",
        "tell Tony the time is wrong",
        "what time is the meeting",
        "",
    ],
)
def test_ambiguous_or_unrelated_queries_do_not_match(transcript):
    assert match_local_query(transcript) is None


def test_ha_queries_match_only_when_kind_is_clear():
    assert match_local_query("what's the temperature").kind == "temperature"
    assert match_local_query("what is the battery").kind == "battery"
    assert match_local_query("what's the house status").kind == "status"
    assert match_local_query("set the temperature to 21") is None


@pytest.mark.asyncio
async def test_time_fastpath_uses_local_timezone():
    result = await resolve_local_fastpath(
        _settings(),
        "what time is it",
        now=FROZEN,
    )
    assert result is not None
    assert result.reply == "It's 11:24 pm."
    assert result.mood == "neutral"


@pytest.mark.asyncio
async def test_date_fastpath_uses_local_timezone():
    result = await resolve_local_fastpath(
        _settings(),
        "what's today's date",
        now=FROZEN,
    )
    assert result is not None
    assert result.reply == "Today is Monday, 28 December 2026."


@pytest.mark.asyncio
async def test_time_fastpath_falls_back_to_utc_without_tzdata(monkeypatch):
    def missing(name: str):
        raise ZoneInfoNotFoundError(name)

    monkeypatch.setattr("app.config.ZoneInfo", missing)
    frozen = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
    result = await resolve_local_fastpath(
        _settings(),
        "what time is it",
        now=frozen,
    )
    assert result is not None
    assert result.reply == "It's 12:00 pm."


@pytest.mark.asyncio
async def test_fastpath_disabled_returns_none():
    result = await resolve_local_fastpath(
        _settings(local_fastpath_enabled=False),
        "what time is it",
        now=FROZEN,
    )
    assert result is None


@pytest.mark.asyncio
async def test_ha_unconfigured_falls_back():
    result = await resolve_local_fastpath(_settings(), "what's the temperature", now=FROZEN)
    assert result is None


@pytest.mark.asyncio
async def test_ha_temperature_is_read_only(monkeypatch):
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        assert request.method == "GET"
        assert request.url.path == "/api/states/sensor.desk_temperature"
        assert request.headers["Authorization"] == "Bearer ha-token"
        return httpx.Response(
            200,
            json={
                "entity_id": "sensor.desk_temperature",
                "state": "21.5",
                "attributes": {"unit_of_measurement": "°C", "friendly_name": "Desk temperature"},
            },
        )

    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        "app.fastpath._ha_client",
        lambda: httpx.AsyncClient(transport=transport, base_url="http://ha.local"),
    )
    result = await resolve_local_fastpath(
        _settings(
            ha_url="http://ha.local",
            ha_token="ha-token",
            ha_temperature_entity="sensor.desk_temperature",
        ),
        "what's the temperature",
        now=FROZEN,
    )
    assert result is not None
    assert "21.5" in result.reply
    assert "°C" in result.reply
    assert calls and all(call.method == "GET" for call in calls)


@pytest.mark.asyncio
async def test_ha_error_falls_back(monkeypatch):
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"message": "boom"})

    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        "app.fastpath._ha_client",
        lambda: httpx.AsyncClient(transport=transport, base_url="http://ha.local"),
    )
    result = await resolve_local_fastpath(
        _settings(
            ha_url="http://ha.local",
            ha_token="ha-token",
            ha_temperature_entity="sensor.desk_temperature",
        ),
        "what's the temperature",
        now=FROZEN,
    )
    assert result is None


def _complete_pending(client, reply="Lamp is on.", mood="happy", timeout=2.5):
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


def test_http_time_query_skips_webhook_and_logs_fastpath(caplog):
    captured = []

    async def poster(*_args, **_kwargs):
        captured.append(True)
        return None

    app = create_app(
        settings=_settings(),
        stt=FakeSTT(),
        tts=FakeTTS(),
        webhook_poster=poster,
    )
    with TestClient(app) as client:
        with caplog.at_level(logging.INFO, logger="tony.bridge"):
            response = client.post("/api/utterance", json={"transcript": "what time is it"})
    assert response.status_code == 200
    body = response.json()
    assert captured == []
    assert body["reply"].startswith("It's ")
    assert body["fastpath"] is True
    assert any("fastpath=true" in record.getMessage() for record in caplog.records)
    assert any("stt_ms=" in record.getMessage() and "tts_ms=" in record.getMessage() for record in caplog.records)


def test_unmatched_query_still_uses_webhook_and_logs_fastpath_false(caplog):
    captured = []

    async def poster(settings, request_id, transcript, client=None):
        captured.append(transcript)
        return None

    app = create_app(
        settings=_settings(),
        stt=FakeSTT("Turn on the desk lamp."),
        tts=FakeTTS(),
        webhook_poster=poster,
    )
    with TestClient(app) as client:
        worker = threading.Thread(target=_complete_pending, args=(client,))
        worker.start()
        with caplog.at_level(logging.INFO, logger="tony.bridge"):
            response = client.post("/api/utterance", json={"transcript": "Please light the desk."})
        worker.join(timeout=3)
    assert response.status_code == 200
    assert captured == ["Please light the desk."]
    assert response.json()["reply"] == "Lamp is on."
    assert response.json()["fastpath"] is False
    assert any("fastpath=false" in record.getMessage() for record in caplog.records)
