"""Shared colours for the dark desk UI."""

from __future__ import annotations

BG = (8, 12, 18)
PANEL = (16, 24, 34)
TEXT = (232, 238, 246)
MUTED = (138, 160, 184)
ACCENT = (94, 224, 197)
PILL = (24, 36, 50)
PILL_ACTIVE = (32, 92, 84)
SPEAKER_MUTED = (196, 58, 72)
TONY_BLACK = (0, 0, 0)
CORAL = (255, 62, 81)  # sampled from Tony's chat icon
CORAL_PINK = (255, 122, 148)
EYE_BLACK = (6, 6, 8)

MOOD_COLORS = {
    "neutral": (94, 224, 197),
    "happy": (126, 224, 129),
    "thinking": (240, 180, 41),
    "alert": (255, 107, 107),
}

STATE_COLORS = {
    "idle": (94, 224, 197),
    "listening": (88, 166, 255),
    "thinking": (240, 180, 41),
    "speaking": (126, 224, 129),
    "error": (255, 107, 107),
}


def mood_color(mood: str) -> tuple[int, int, int]:
    return MOOD_COLORS.get(mood, MOOD_COLORS["neutral"])


def state_color(state: str) -> tuple[int, int, int]:
    return STATE_COLORS.get(state, STATE_COLORS["idle"])
