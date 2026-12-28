"""In-memory session, pending-reply, and recent-turn state."""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket


VALID_MOODS = {"neutral", "happy", "thinking", "alert"}
VALID_STATES = {"idle", "listening", "thinking", "speaking", "error"}


@dataclass
class PendingTurn:
    request_id: str
    transcript: str
    future: asyncio.Future
    source: str


@dataclass
class RecentTurn:
    request_id: str
    transcript: str
    reply: str = ""
    mood: str = "neutral"
    status: str = "pending"

    def as_dict(self) -> dict[str, str]:
        return {
            "request_id": self.request_id,
            "transcript": self.transcript,
            "reply": self.reply,
            "mood": self.mood,
            "status": self.status,
        }


@dataclass
class BridgeState:
    recent_limit: int = 40
    clients: set[WebSocket] = field(default_factory=set)
    pending: dict[str, PendingTurn] = field(default_factory=dict)
    recent: deque[RecentTurn] = field(default_factory=deque)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def __post_init__(self) -> None:
        self.recent = deque(maxlen=self.recent_limit)

    @property
    def client_count(self) -> int:
        return len(self.clients)

    def remember(self, turn: RecentTurn) -> None:
        self.recent.appendleft(turn)

    def update_turn(self, request_id: str, **fields: Any) -> None:
        for turn in self.recent:
            if turn.request_id == request_id:
                for key, value in fields.items():
                    setattr(turn, key, value)
                return

    def recent_payload(self) -> list[dict[str, str]]:
        return [turn.as_dict() for turn in self.recent]
