from pathlib import Path

from tony_companion.app import CompanionApp
from tony_companion.config import load_config
from tony_companion.ui.display import logical_to_native, native_to_logical
from tony_companion.ui.layout import SPEAKER_MUTE_RECT, TALK_RECT


def test_touch_toggles_style_mute_and_talk(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STATE_PATH", str(tmp_path / "state.json"))
    config = load_config(demo=True, fullscreen=False)
    config.state_path = tmp_path / "state.json"
    app = CompanionApp(config)
    assert app.handle_tap(720, 30) == "style"
    assert app.scene.style == "orb"
    assert app.handle_tap(40, 30) == "mute"
    assert app.muted is True
    app.muted = False
    assert app.handle_tap(400, 214) == "avatar"
    assert app.recording is True
    talk_x, talk_y, talk_w, talk_h = TALK_RECT
    app.handle_tap(talk_x + talk_w // 2, talk_y + talk_h // 2)
    assert app.recording is False


def test_rotated_hyperpixel_touch_hits_style_pill(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STATE_PATH", str(tmp_path / "state.json"))
    config = load_config(demo=True, fullscreen=False)
    config.state_path = tmp_path / "state.json"
    app = CompanionApp(config)
    # Native portrait tap that corresponds to the logical Tony/Orb pill.
    native = (479 - 30, 720)
    lx, ly = native_to_logical(native[0], native[1], 480, 800, 90)
    assert (lx, ly) == (720, 30)
    assert app.handle_tap(lx, ly) == "style"
    assert app.scene.style == "orb"


def _mute_center() -> tuple[int, int]:
    mx, my, mw, mh = SPEAKER_MUTE_RECT
    return mx + mw // 2, my + mh // 2


def test_touch_toggles_speaker_mute(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STATE_PATH", str(tmp_path / "state.json"))
    config = load_config(demo=True, fullscreen=False)
    config.state_path = tmp_path / "state.json"
    app = CompanionApp(config)
    assert app.speaker_muted is False
    center = _mute_center()
    assert app.handle_tap(*center) == "speaker_mute"
    assert app.speaker_muted is True
    assert app.muted is False
    assert app.handle_tap(*center) == "speaker_mute"
    assert app.speaker_muted is False


def test_rotated_touch_hits_speaker_mute_button(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STATE_PATH", str(tmp_path / "state.json"))
    config = load_config(demo=True, fullscreen=False)
    config.state_path = tmp_path / "state.json"
    app = CompanionApp(config)
    center = _mute_center()
    cases = (
        (800, 480, 0),
        (480, 800, 90),
        (800, 480, 180),
        (480, 800, 270),
    )
    for native_w, native_h, rotation in cases:
        nx, ny = logical_to_native(center[0], center[1], native_w, native_h, rotation)
        lx, ly = native_to_logical(nx, ny, native_w, native_h, rotation)
        assert (lx, ly) == center
        app.speaker_muted = False
        assert app.handle_tap(lx, ly) == "speaker_mute"
        assert app.speaker_muted is True
