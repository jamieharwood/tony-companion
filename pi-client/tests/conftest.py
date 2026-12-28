from __future__ import annotations

import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")


@pytest.fixture(scope="session")
def pygame_display():
    import pygame

    pygame.init()
    screen = pygame.display.set_mode((800, 480))
    yield screen
    pygame.quit()
