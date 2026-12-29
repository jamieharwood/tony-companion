from __future__ import annotations

import os

import pytest

from tony_companion.ui.theme import apply_theme

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")


@pytest.fixture(autouse=True)
def _reset_avatar_theme():
    apply_theme("purple")
    yield
    apply_theme("purple")


@pytest.fixture(scope="session")
def pygame_display():
    import pygame

    pygame.init()
    screen = pygame.display.set_mode((800, 480))
    yield screen
    pygame.quit()
