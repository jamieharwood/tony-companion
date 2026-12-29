import pygame

from tony_companion.config import load_config
from tony_companion.ui.face import BODY_CONTOUR, FaceAvatar, blink_amount, idle_look
from tony_companion.ui.hud import Hud, style_pill_label
from tony_companion.ui.scene import Scene
from tony_companion.ui.layout import SPEAKER_MUTE_RECT
from tony_companion.ui.theme import CORAL, PILL, SPEAKER_MUTED, apply_theme

STATES = ("idle", "listening", "thinking", "speaking", "error")
STYLES = ("face", "orb")
MOODS = ("neutral", "happy", "thinking", "alert")


def test_face_and_orb_render_all_states(pygame_display):
    envelope = [0.1, 0.4, 0.8, 0.5, 0.2] * 8
    for style in STYLES:
        scene = Scene(style)
        scene.time = 0.8
        for state in STATES:
            for mood in MOODS:
                surface = pygame.Surface((800, 480))
                scene.render(
                    surface,
                    state=state,
                    mood=mood,
                    amplitude=0.7 if state == "speaking" else 0.1,
                    envelope=envelope,
                    muted=False,
                    connected=True,
                    caption=f"{style} {state}",
                    recording=state == "listening",
                )
                # A non-background pixel near the avatar centre proves the renderer drew.
                color = surface.get_at((400, 214))
                assert color[0] + color[1] + color[2] > 0
                assert surface.get_size() == (800, 480)


def test_tony_face_uses_chat_icon_coral(pygame_display):
    apply_theme("teal")
    scene = Scene("face")
    scene.time = 0.4
    surface = pygame.Surface((800, 480))
    scene.render(
        surface,
        state="idle",
        mood="neutral",
        amplitude=0.0,
        envelope=[],
        muted=False,
        connected=True,
        caption="Tony idle",
        recording=False,
    )
    coral_hits = 0
    for dx in range(-18, 19, 6):
        for dy in range(-18, 19, 6):
            color = surface.get_at((400 + dx, 230 + dy))
            if color[0] > 220 and 40 <= color[1] <= 90 and 60 <= color[2] <= 110:
                coral_hits += 1
    assert coral_hits >= 8
    assert CORAL == (255, 62, 81)
    assert 44 <= len(BODY_CONTOUR) <= 56
    assert style_pill_label("face") == "Jarvis"
    assert style_pill_label("orb") == "Orb"


def test_render_uses_assistant_name_jarvis(pygame_display, monkeypatch):
    monkeypatch.setenv("ASSISTANT_NAME", "Jarvis")
    config = load_config(demo=True, fullscreen=False)
    assert config.assistant_name == "Jarvis"
    assert style_pill_label("face", config.assistant_name) == "Jarvis"
    assert style_pill_label("orb", config.assistant_name) == "Orb"

    hud = Hud(assistant_name=config.assistant_name)
    assert hud._default_caption("thinking", False) == "Jarvis is thinking…"
    assert hud._default_caption("speaking", False) == "Jarvis is speaking…"
    assert hud._default_caption("idle", False) == "Tap Talk or the avatar to speak with Jarvis."
    assert hud._default_caption("listening", True) == "Listening…"

    scene = Scene("face", assistant_name=config.assistant_name)
    scene.time = 0.4
    surface = pygame.Surface((800, 480))
    scene.render(
        surface,
        state="idle",
        mood="neutral",
        amplitude=0.0,
        envelope=[],
        muted=False,
        connected=True,
        caption="",
        recording=False,
    )
    assert scene.hud.assistant_name == "Jarvis"
    assert surface.get_size() == (800, 480)


def test_tony_blink_and_look_are_smooth():
    assert blink_amount(0.4) == 0.0
    mid_blink = blink_amount(2.28)
    assert 0.2 < mid_blink <= 1.0
    left = idle_look(8.0)
    right = idle_look(8.9)
    assert left[0] < -0.4
    assert right[0] > 0.4
    avatar = FaceAvatar()
    avatar.update(0.016)
    assert avatar.time > 0.0


def test_style_crossfade_switches(pygame_display):
    scene = Scene("face")
    scene.set_style("orb")
    assert scene.style == "orb"
    assert scene.crossfade == 0.0
    scene.update(0.5)
    assert 0.0 < scene.crossfade <= 1.0


def test_speaker_mute_button_uses_cached_coral_when_muted(pygame_display):
    scene = Scene("face")
    surface = pygame.Surface((800, 480))
    mx, my, mw, mh = SPEAKER_MUTE_RECT
    sample = (mx + 12, my + mh // 2)
    scene.render(
        surface,
        state="idle",
        mood="neutral",
        amplitude=0.0,
        envelope=[],
        muted=False,
        connected=True,
        caption="Tony idle",
        recording=False,
        speaker_muted=False,
    )
    unmuted = surface.get_at(sample)[:3]
    scene.render(
        surface,
        state="idle",
        mood="neutral",
        amplitude=0.0,
        envelope=[],
        muted=False,
        connected=True,
        caption="Tony idle",
        recording=False,
        speaker_muted=True,
    )
    muted = surface.get_at(sample)[:3]
    assert unmuted == PILL
    assert muted == SPEAKER_MUTED
    assert scene.hud._speaker_mute_cache[False] is scene.hud._speaker_mute_button(False)
    assert scene.hud._speaker_mute_cache[True] is scene.hud._speaker_mute_button(True)
