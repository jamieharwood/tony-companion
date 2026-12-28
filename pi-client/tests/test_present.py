from __future__ import annotations

from pathlib import Path

import pygame
import pytest

from tony_companion.app import CompanionApp
from tony_companion.config import load_config
from tony_companion.ui.layout import HEIGHT, WIDTH


@pytest.fixture
def companion(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STATE_PATH", str(tmp_path / "state.json"))
    config = load_config(demo=True, fullscreen=False)
    config.state_path = tmp_path / "state.json"
    return CompanionApp(config)


def _canvas_with_marker() -> pygame.Surface:
    canvas = pygame.Surface((WIDTH, HEIGHT))
    canvas.fill((8, 8, 12))
    canvas.set_at((0, 0), (255, 62, 81))
    canvas.set_at((WIDTH - 1, HEIGHT - 1), (40, 200, 90))
    return canvas


@pytest.mark.parametrize("rotation,native_size", ((90, (480, 800)), (270, (480, 800))))
def test_present_rotates_portrait_hyperpixel_without_nameerror(
    companion: CompanionApp,
    pygame_display,
    rotation: int,
    native_size: tuple[int, int],
):
    del pygame_display
    screen = pygame.display.set_mode(native_size)
    canvas = _canvas_with_marker()
    companion._present(screen, canvas, rotation)
    assert screen.get_size() == native_size
    rotated = pygame.transform.rotate(canvas, -rotation)
    assert screen.get_at((0, 0))[:3] == rotated.get_at((0, 0))[:3]
    assert screen.get_at((native_size[0] - 1, native_size[1] - 1))[:3] == rotated.get_at(
        (native_size[0] - 1, native_size[1] - 1)
    )[:3]


def test_present_blits_unrotated_landscape_canvas(companion: CompanionApp, pygame_display):
    del pygame_display
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    canvas = _canvas_with_marker()
    companion._present(screen, canvas, 0)
    assert screen.get_at((0, 0))[:3] == (255, 62, 81)
    assert screen.get_at((WIDTH - 1, HEIGHT - 1))[:3] == (40, 200, 90)
