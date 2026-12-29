from __future__ import annotations

import ast
from pathlib import Path

from tony_companion.config import load_config
from tony_companion.ui import avatar_spec, theme
from tony_companion.ui.face import BODY_CONTOUR, compute_pose

UI_DIR = Path(__file__).resolve().parents[1] / "tony_companion" / "ui"
RENDERER_MODULES = ("face.py", "orb.py", "scene.py", "hud.py")
SPEC_COLORS = {
    avatar_spec.BODY_COLOR,
    avatar_spec.HIGHLIGHT_COLOR,
    avatar_spec.DOT_COLOR,
    avatar_spec.GLOW_COLOR,
    avatar_spec.TRAIL_COLOR,
    avatar_spec.SPARK_COLOR,
    avatar_spec.EYE_COLOR,
    avatar_spec.ALERT_COLOR,
    (255, 62, 81),
    (255, 122, 148),
    (94, 224, 197),
}


def _rgb_tuples(path: Path) -> list[tuple[int, int, int]]:
    tree = ast.parse(path.read_text())
    found: list[tuple[int, int, int]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Tuple) or len(node.elts) != 3:
            continue
        values: list[int] = []
        for elt in node.elts:
            if isinstance(elt, ast.Constant) and isinstance(elt.value, int):
                values.append(elt.value)
        if len(values) == 3:
            found.append((values[0], values[1], values[2]))
    return found


def test_defaults_are_jarvis_and_purple(monkeypatch):
    monkeypatch.delenv("ASSISTANT_NAME", raising=False)
    monkeypatch.delenv("AVATAR_THEME", raising=False)
    monkeypatch.delenv("AVATAR_ACCENT", raising=False)
    monkeypatch.delenv("ANIMATION_LEVEL", raising=False)
    config = load_config(demo=True, fullscreen=False)
    assert avatar_spec.NAME == "Jarvis"
    assert avatar_spec.DEFAULT_THEME == "purple"
    assert avatar_spec.BODY_HEX == "#A97FFF"
    assert avatar_spec.BODY_COLOR == (169, 127, 255)
    assert config.assistant_name == "Jarvis"
    assert config.avatar_theme == "purple"
    assert config.animation_level == avatar_spec.DEFAULT_ANIMATION_LEVEL
    assert theme.FACE_BODY == avatar_spec.BODY_COLOR
    assert BODY_CONTOUR == avatar_spec.BODY_CONTOUR


def test_spec_defines_required_motions():
    assert set(avatar_spec.MOTIONS) >= {
        "slide",
        "spin",
        "flip",
        "orbit",
        "speech_pulse",
        "happy_flip",
    }
    assert avatar_spec.MOTIONS["slide"]["duration"] == avatar_spec.SLIDE_DURATION
    assert avatar_spec.MOTIONS["spin"]["duration"] == avatar_spec.SPIN_DURATION
    assert avatar_spec.MOTIONS["flip"]["duration"] == avatar_spec.FLIP_DURATION
    assert avatar_spec.ALERT_TINT <= 0.2
    pose = compute_pose("idle", "alert", 0.0, 0.4)
    assert pose["move"] in {"breathe", "state", "error"}


def test_renderers_read_avatar_colours_from_spec():
    for name in RENDERER_MODULES:
        path = UI_DIR / name
        source = path.read_text()
        hardcoded = [color for color in _rgb_tuples(path) if color in SPEC_COLORS]
        assert hardcoded == [], f"{name} hard-codes avatar colours: {hardcoded}"
        if name == "face.py":
            assert "avatar_spec" in source
            assert "theme.FACE_BODY" in source
            assert "EYE_COLOR" in source
