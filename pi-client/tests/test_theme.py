from __future__ import annotations

import pygame

from tony_companion.config import load_config
from tony_companion.ui import theme
from tony_companion.ui.scene import Scene

TEAL_ACCENT = (94, 224, 197)
TEAL_MOODS = {
    "neutral": (94, 224, 197),
    "happy": (126, 224, 129),
    "thinking": (240, 180, 41),
    "alert": (255, 107, 107),
}
TEAL_STATES = {
    "idle": (94, 224, 197),
    "listening": (88, 166, 255),
    "thinking": (240, 180, 41),
    "speaking": (126, 224, 129),
    "error": (255, 107, 107),
}
PURPLE_ACCENT = (169, 127, 255)  # #A97FFF
OVERRIDE_ACCENT = (255, 0, 170)  # #FF00AA
STATES = ("idle", "listening", "thinking", "speaking", "error")
MOODS = ("neutral", "happy", "thinking", "alert")


def _is_purple_family(color: tuple[int, int, int]) -> bool:
    red, green, blue = color
    return blue > red > green and blue >= 140


def _count_matching_pixels(surface: pygame.Surface, predicate, step: int = 4) -> int:
    hits = 0
    width, height = surface.get_size()
    for x in range(0, width, step):
        for y in range(0, height, step):
            if predicate(surface.get_at((x, y))[:3]):
                hits += 1
    return hits


def test_default_theme_matches_jarvis_purple_palette(monkeypatch):
    monkeypatch.delenv("AVATAR_THEME", raising=False)
    monkeypatch.delenv("AVATAR_ACCENT", raising=False)
    config = load_config(demo=True, fullscreen=False)
    assert config.avatar_theme == "purple"
    assert config.assistant_name == "Jarvis"
    assert config.avatar_accent == ""
    assert theme.THEME_NAME == "purple"
    assert theme.ACCENT == PURPLE_ACCENT
    assert theme.FACE_BODY == PURPLE_ACCENT
    assert theme.FACE_BODY != (255, 62, 81)
    assert theme.mood_color("neutral") == PURPLE_ACCENT
    assert theme.state_color("idle") == PURPLE_ACCENT


def test_teal_theme_remains_available(monkeypatch):
    monkeypatch.setenv("AVATAR_THEME", "teal")
    monkeypatch.delenv("AVATAR_ACCENT", raising=False)
    config = load_config(demo=True, fullscreen=False)
    assert config.avatar_theme == "teal"
    assert theme.THEME_NAME == "teal"
    assert theme.ACCENT == TEAL_ACCENT
    assert theme.PILL_ACTIVE == (32, 92, 84)
    assert theme.CORAL == (255, 62, 81)
    assert theme.FACE_BODY == (255, 62, 81)
    assert theme.MOOD_COLORS == TEAL_MOODS
    assert theme.STATE_COLORS == TEAL_STATES


def test_purple_preset_uses_purple_idle_and_distinct_states(monkeypatch):
    monkeypatch.setenv("AVATAR_THEME", "purple")
    monkeypatch.delenv("AVATAR_ACCENT", raising=False)
    config = load_config(demo=True, fullscreen=False)
    assert config.avatar_theme == "purple"
    assert theme.THEME_NAME == "purple"
    assert theme.ACCENT == PURPLE_ACCENT
    assert theme.MOOD_COLORS["neutral"] == PURPLE_ACCENT
    assert theme.STATE_COLORS["idle"] == PURPLE_ACCENT
    assert _is_purple_family(theme.ACCENT)
    assert _is_purple_family(theme.FACE_BODY)
    assert theme.FACE_BODY != (255, 62, 81)

    state_colors = [theme.state_color(state) for state in STATES]
    assert len(set(state_colors)) == len(STATES)
    mood_colors = [theme.mood_color(mood) for mood in MOODS]
    assert len(set(mood_colors)) == len(MOODS)
    for state in ("listening", "thinking", "speaking", "error"):
        assert theme.state_color(state) != theme.state_color("idle")
    assert theme.mood_color("alert") != theme.mood_color("neutral")
    assert theme.PILL_ACTIVE != (32, 92, 84)


def test_hex_accent_override_replaces_idle_and_hud_accent(monkeypatch):
    monkeypatch.setenv("AVATAR_THEME", "teal")
    monkeypatch.setenv("AVATAR_ACCENT", "#FF00AA")
    config = load_config(demo=True, fullscreen=False)
    assert config.avatar_accent == "#FF00AA"
    assert theme.ACCENT == OVERRIDE_ACCENT
    assert theme.MOOD_COLORS["neutral"] == OVERRIDE_ACCENT
    assert theme.STATE_COLORS["idle"] == OVERRIDE_ACCENT
    assert theme.FACE_BODY == OVERRIDE_ACCENT
    # Non-idle states stay distinct from the override.
    assert theme.state_color("listening") != OVERRIDE_ACCENT
    assert theme.state_color("error") != OVERRIDE_ACCENT


def test_invalid_hex_falls_back_to_theme_accent(monkeypatch):
    monkeypatch.setenv("AVATAR_THEME", "purple")
    monkeypatch.setenv("AVATAR_ACCENT", "not-a-color")
    config = load_config(demo=True, fullscreen=False)
    assert config.avatar_theme == "purple"
    assert theme.ACCENT == PURPLE_ACCENT
    assert theme.STATE_COLORS["idle"] == PURPLE_ACCENT

    monkeypatch.setenv("AVATAR_THEME", "teal")
    monkeypatch.setenv("AVATAR_ACCENT", "#GGHHII")
    load_config(demo=True, fullscreen=False)
    assert theme.ACCENT == TEAL_ACCENT
    assert theme.MOOD_COLORS == TEAL_MOODS
    assert theme.STATE_COLORS == TEAL_STATES


def test_unknown_theme_falls_back_to_purple(monkeypatch):
    monkeypatch.setenv("AVATAR_THEME", "chartreuse")
    monkeypatch.delenv("AVATAR_ACCENT", raising=False)
    config = load_config(demo=True, fullscreen=False)
    assert config.avatar_theme == "purple"
    assert theme.ACCENT == PURPLE_ACCENT


def test_purple_face_and_orb_render_smoke(pygame_display, monkeypatch):
    monkeypatch.setenv("AVATAR_THEME", "purple")
    monkeypatch.delenv("AVATAR_ACCENT", raising=False)
    load_config(demo=True, fullscreen=False)
    envelope = [0.1, 0.4, 0.8, 0.5, 0.2] * 8

    def is_purple_pixel(color: tuple[int, int, int]) -> bool:
        red, green, blue = color
        return blue > 140 and red > 80 and green < red and green < blue

    for style in ("face", "orb"):
        scene = Scene(style, assistant_name="Jarvis")
        scene.time = 0.8
        for state in STATES:
            surface = pygame.Surface((800, 480))
            scene.render(
                surface,
                state=state,
                mood="neutral",
                amplitude=0.7 if state == "speaking" else 0.1,
                envelope=envelope,
                muted=False,
                connected=True,
                caption=f"Jarvis {style} {state}",
                recording=state == "listening",
            )
            assert surface.get_size() == (800, 480)
            assert surface.get_at((400, 214))[0] + surface.get_at((400, 214))[1] + surface.get_at((400, 214))[2] > 0
            if state == "idle":
                assert _count_matching_pixels(surface, is_purple_pixel) >= 12
                # Status dot uses the theme accent.
                assert surface.get_at((148, 32))[:3] == PURPLE_ACCENT
                coral_hits = _count_matching_pixels(
                    surface,
                    lambda color: color[0] > 220 and 40 <= color[1] <= 90 and 60 <= color[2] <= 110,
                )
                assert coral_hits == 0
