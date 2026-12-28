"""Local fast-path answers for simple time, date, and read-only Home Assistant queries."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from app.config import Settings

logger = logging.getLogger("tony.bridge")

_TIME_QUERIES = {
    "what time is it",
    "what time is it now",
    "whats the time",
    "whats the time now",
    "what is the time",
    "what is the time now",
    "tell me the time",
    "current time",
}
_DATE_QUERIES = {
    "whats todays date",
    "what is todays date",
    "whats the date",
    "what is the date",
    "what day is it",
    "what day is today",
    "whats today",
    "what is today",
}
_TEMPERATURE_QUERIES = {
    "whats the temperature",
    "what is the temperature",
    "whats the temp",
    "what is the temp",
    "how warm is it",
}
_BATTERY_QUERIES = {
    "whats the battery",
    "what is the battery",
    "whats the battery level",
    "what is the battery level",
    "how much battery is left",
}
_STATUS_QUERIES = {
    "whats the status",
    "what is the status",
    "whats the house status",
    "what is the house status",
    "whats the home status",
    "what is the home status",
    "house status",
    "home status",
}


@dataclass(frozen=True)
class FastPathMatch:
    kind: str


@dataclass(frozen=True)
class FastPathResult:
    reply: str
    mood: str = "neutral"
    kind: str = ""


def normalize_transcript(text: str) -> str:
    lowered = (text or "").strip().lower()
    lowered = lowered.replace("'", "").replace("’", "").replace("‘", "")
    lowered = re.sub(r"[^a-z0-9\s]", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


def match_local_query(transcript: str) -> FastPathMatch | None:
    normalized = normalize_transcript(transcript)
    if not normalized:
        return None
    if normalized in _TIME_QUERIES:
        return FastPathMatch("time")
    if normalized in _DATE_QUERIES:
        return FastPathMatch("date")
    if normalized in _TEMPERATURE_QUERIES:
        return FastPathMatch("temperature")
    if normalized in _BATTERY_QUERIES:
        return FastPathMatch("battery")
    if normalized in _STATUS_QUERIES:
        return FastPathMatch("status")
    return None


def _ha_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=3.0)


def _local_now(settings: Settings, now: datetime | None) -> datetime:
    try:
        zone = ZoneInfo(settings.local_timezone)
    except ZoneInfoNotFoundError:
        zone = ZoneInfo("Europe/London")
    if now is None:
        return datetime.now(zone)
    if now.tzinfo is None:
        return now.replace(tzinfo=zone)
    return now.astimezone(zone)


def format_time_reply(now: datetime) -> str:
    stamp = now.strftime("%I:%M %p").lstrip("0").lower()
    return f"It's {stamp}."


def format_date_reply(now: datetime) -> str:
    return f"Today is {now.strftime('%A')}, {now.day} {now.strftime('%B %Y')}."


def _ha_configured(settings: Settings) -> bool:
    return bool(settings.ha_url and settings.ha_token)


def _entity_for_kind(settings: Settings, kind: str) -> str:
    if kind == "temperature":
        return settings.ha_temperature_entity
    if kind == "battery":
        return settings.ha_battery_entity
    if kind == "status":
        return settings.ha_status_entity
    return ""


def format_ha_reply(kind: str, payload: dict[str, Any]) -> str | None:
    state = str(payload.get("state") or "").strip()
    if not state or state.lower() in {"unknown", "unavailable"}:
        return None
    attributes = payload.get("attributes") or {}
    unit = str(attributes.get("unit_of_measurement") or "").strip()
    name = str(attributes.get("friendly_name") or "").strip()
    value = f"{state} {unit}".strip()
    if kind == "temperature":
        label = name or "Temperature"
        return f"{label} is {value}."
    if kind == "battery":
        label = name or "Battery"
        return f"{label} is {value}."
    if kind == "status":
        label = name or "Status"
        return f"{label} is {value}."
    return None


async def fetch_ha_state(settings: Settings, entity_id: str) -> dict[str, Any] | None:
    if not _ha_configured(settings) or not entity_id:
        return None
    url = settings.ha_url.rstrip("/") + f"/api/states/{entity_id}"
    headers = {"Authorization": f"Bearer {settings.ha_token}"}
    try:
        async with _ha_client() as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            payload = response.json()
    except Exception:  # noqa: BLE001 — any HA failure falls back to the webhook
        logger.info("Home Assistant fast-path lookup failed for %s", entity_id)
        return None
    if not isinstance(payload, dict):
        return None
    return payload


async def resolve_local_fastpath(
    settings: Settings,
    transcript: str,
    now: datetime | None = None,
) -> FastPathResult | None:
    if not settings.local_fastpath_enabled:
        return None
    matched = match_local_query(transcript)
    if matched is None:
        return None
    local_now = _local_now(settings, now)
    if matched.kind == "time":
        return FastPathResult(reply=format_time_reply(local_now), kind="time")
    if matched.kind == "date":
        return FastPathResult(reply=format_date_reply(local_now), kind="date")
    if matched.kind in {"temperature", "battery", "status"}:
        entity_id = _entity_for_kind(settings, matched.kind)
        payload = await fetch_ha_state(settings, entity_id)
        if payload is None:
            return None
        reply = format_ha_reply(matched.kind, payload)
        if not reply:
            return None
        return FastPathResult(reply=reply, kind=matched.kind)
    return None
