from pathlib import Path

from tony_companion.app import CompanionApp
from tony_companion.config import load_config
from tony_companion.ui.display import native_to_logical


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
    app.handle_tap(400, 440)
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
