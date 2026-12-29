"""Shared colours for the dark desk UI.

Palettes are resolved once from AVATAR_THEME / AVATAR_ACCENT so the 30 FPS
Pi render loop can reuse precomputed RGB tuples and baked glow colours.
"""

from __future__ import annotations

import os
from typing import TypedDict

from tony_companion.ui.avatar_spec import (
    BODY_COLOR,
    DEFAULT_THEME,
    DOT_COLOR,
    HIGHLIGHT_COLOR,
    PILL_ACTIVE as JARVIS_PILL_ACTIVE,
    PURPLE_MOODS,
    PURPLE_STATES,
)

Color = tuple[int, int, int]


class ThemePreset(TypedDict):
    accent: Color
    pill_active: Color
    face_body: Color
    face_highlight: Color
    face_dot: Color
    moods: dict[str, Color]
    states: dict[str, Color]


BG = (8, 12, 18)
PANEL = (16, 24, 34)
TEXT = (232, 238, 246)
MUTED = (138, 160, 184)
PILL = (24, 36, 50)
SPEAKER_MUTED = (196, 58, 72)
TONY_BLACK = (0, 0, 0)
CORAL = (255, 62, 81)  # sampled from Tony's chat icon
CORAL_PINK = (255, 122, 148)
EYE_BLACK = (6, 6, 8)

# Active palette values. apply_theme() rebinds these; renderers must read
# them from this module (theme.ACCENT) rather than importing the tuples.
ACCENT: Color = (94, 224, 197)
PILL_ACTIVE: Color = (32, 92, 84)
FACE_BODY: Color = CORAL
FACE_HIGHLIGHT: Color = CORAL_PINK
FACE_DOT: Color = (255, 236, 240)
FACE_BODY_A100: tuple[int, int, int, int] = (*CORAL, 100)
FACE_HIGHLIGHT_A36: tuple[int, int, int, int] = (*CORAL_PINK, 36)
THEME_NAME = DEFAULT_THEME

MOOD_COLORS: dict[str, Color] = {
    "neutral": (94, 224, 197),
    "happy": (126, 224, 129),
    "thinking": (240, 180, 41),
    "alert": (255, 107, 107),
}

STATE_COLORS: dict[str, Color] = {
    "idle": (94, 224, 197),
    "listening": (88, 166, 255),
    "thinking": (240, 180, 41),
    "speaking": (126, 224, 129),
    "error": (255, 107, 107),
}

_TEAL: ThemePreset = {
    "accent": (94, 224, 197),
    "pill_active": (32, 92, 84),
    "face_body": CORAL,
    "face_highlight": CORAL_PINK,
    "face_dot": (255, 236, 240),
    "moods": {
        "neutral": (94, 224, 197),
        "happy": (126, 224, 129),
        "thinking": (240, 180, 41),
        "alert": (255, 107, 107),
    },
    "states": {
        "idle": (94, 224, 197),
        "listening": (88, 166, 255),
        "thinking": (240, 180, 41),
        "speaking": (126, 224, 129),
        "error": (255, 107, 107),
    },
}

_PURPLE: ThemePreset = {
    "accent": BODY_COLOR,
    "pill_active": JARVIS_PILL_ACTIVE,
    "face_body": BODY_COLOR,
    "face_highlight": HIGHLIGHT_COLOR,
    "face_dot": DOT_COLOR,
    "moods": dict(PURPLE_MOODS),
    "states": dict(PURPLE_STATES),
}

_PRESETS: dict[str, ThemePreset] = {
    "teal": _TEAL,
    "purple": _PURPLE,
}


def parse_hex_color(value: str | None) -> Color | None:
    raw = (value or "").strip()
    if raw.startswith("#"):
        raw = raw[1:]
    if len(raw) != 6:
        return None
    try:
        return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)
    except ValueError:
        return None


def resolve_theme_name(name: str | None) -> str:
    key = (name or DEFAULT_THEME).strip().lower() or DEFAULT_THEME
    if key not in _PRESETS:
        return DEFAULT_THEME
    return key


def _lighten(color: Color, amount: float) -> Color:
    red, green, blue = color
    return (
        min(255, int(red + (255 - red) * amount)),
        min(255, int(green + (255 - green) * amount)),
        min(255, int(blue + (255 - blue) * amount)),
    )


def _darken(color: Color, factor: float) -> Color:
    red, green, blue = color
    return (
        max(0, int(red * factor)),
        max(0, int(green * factor)),
        max(0, int(blue * factor)),
    )


def apply_theme(name: str | None = DEFAULT_THEME, accent: str | None = None) -> str:
    """Install a named palette, optionally overriding the idle/HUD accent."""
    global ACCENT, PILL_ACTIVE, FACE_BODY, FACE_HIGHLIGHT, FACE_DOT
    global FACE_BODY_A100, FACE_HIGHLIGHT_A36, THEME_NAME

    resolved = resolve_theme_name(name)
    preset = _PRESETS[resolved]
    moods = dict(preset["moods"])
    states = dict(preset["states"])
    accent_color = preset["accent"]
    pill_active = preset["pill_active"]
    face_body = preset["face_body"]
    face_highlight = preset["face_highlight"]
    face_dot = preset["face_dot"]

    override = parse_hex_color(accent)
    if override is not None:
        accent_color = override
        moods["neutral"] = override
        states["idle"] = override
        face_body = override
        face_highlight = _lighten(override, 0.38)
        face_dot = _lighten(override, 0.82)
        pill_active = _darken(override, 0.42)

    ACCENT = accent_color
    PILL_ACTIVE = pill_active
    FACE_BODY = face_body
    FACE_HIGHLIGHT = face_highlight
    FACE_DOT = face_dot
    FACE_BODY_A100 = (*face_body, 100)
    FACE_HIGHLIGHT_A36 = (*face_highlight, 36)
    THEME_NAME = resolved
    MOOD_COLORS.clear()
    MOOD_COLORS.update(moods)
    STATE_COLORS.clear()
    STATE_COLORS.update(states)
    return resolved


def apply_from_env() -> str:
    return apply_theme(os.environ.get("AVATAR_THEME", DEFAULT_THEME), os.environ.get("AVATAR_ACCENT"))


def mood_color(mood: str) -> Color:
    return MOOD_COLORS.get(mood, MOOD_COLORS["neutral"])


def state_color(state: str) -> Color:
    return STATE_COLORS.get(state, STATE_COLORS["idle"])


apply_from_env()
