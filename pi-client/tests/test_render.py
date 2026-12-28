import pygame

from tony_companion.ui.scene import Scene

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


def test_style_crossfade_switches(pygame_display):
    scene = Scene("face")
    scene.set_style("orb")
    assert scene.style == "orb"
    assert scene.crossfade == 0.0
    scene.update(0.5)
    assert 0.0 < scene.crossfade <= 1.0
