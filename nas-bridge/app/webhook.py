"""Tony Link webhook signing and dispatch."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import Settings


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sign_body(secret: str, body: bytes) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def build_webhook_payload(request_id: str, transcript: str, timestamp: str | None = None) -> dict[str, str]:
    return {
        "request_id": request_id,
        "transcript": transcript,
        "timestamp": timestamp or utc_now_iso(),
    }


def encode_payload(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


async def post_tony_webhook(
    settings: Settings,
    request_id: str,
    transcript: str,
    client: httpx.AsyncClient | None = None,
) -> httpx.Response | None:
    if not settings.tony_webhook_url:
        return None
    payload = build_webhook_payload(request_id, transcript)
    body = encode_payload(payload)
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {settings.tony_webhook_secret}",
        "X-Hub-Signature-256": sign_body(settings.tony_webhook_secret, body),
    }
    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=20.0)
    try:
        return await http.post(settings.tony_webhook_url, content=body, headers=headers)
    finally:
        if owns_client:
            await http.aclose()
