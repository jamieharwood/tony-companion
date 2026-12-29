"""Hit targets and layout constants for the 800×480 touchscreen."""

from __future__ import annotations

from dataclasses import dataclass

WIDTH = 800
HEIGHT = 480

MUTE_RECT = (16, 14, 118, 36)
STYLE_RECT = (666, 14, 118, 36)
TALK_RECT = (443, 416, 180, 50)
SPEAKER_MUTE_RECT = (182, 416, 168, 50)
STATUS_DOT = (148, 32, 8)
AVATAR_CENTER = (400, 214)
AVATAR_RADIUS = 142
# Wider than the resting blob so taps still land while Tony slides or orbits.
AVATAR_HIT_RX = 196
AVATAR_HIT_RY = 142
CAPTION_RECT = (24, 368, 752, 42)


@dataclass(frozen=True)
class Hit:
    name: str


def _inside(rect: tuple[int, int, int, int], x: int, y: int) -> bool:
    rx, ry, rw, rh = rect
    return rx <= x <= rx + rw and ry <= y <= ry + rh


def hit_test(x: int, y: int) -> str | None:
    if _inside(MUTE_RECT, x, y):
        return "mute"
    if _inside(STYLE_RECT, x, y):
        return "style"
    if _inside(SPEAKER_MUTE_RECT, x, y):
        return "speaker_mute"
    if _inside(TALK_RECT, x, y):
        return "talk"
    cx, cy = AVATAR_CENTER
    dx = (x - cx) / AVATAR_HIT_RX
    dy = (y - cy) / AVATAR_HIT_RY
    if dx * dx + dy * dy <= 1.0:
        return "avatar"
    return None
