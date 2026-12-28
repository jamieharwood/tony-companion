#!/usr/bin/env python3
"""Render 800×480 preview screenshots for Tony and Orb styles."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

from tony_companion.ui.scene import Scene  # noqa: E402

PREVIEWS = [
    ("tony-idle.png", "face", "idle", "neutral", 0.0, 1.35, "Tap Talk or the avatar to speak with Tony."),
    ("tony-listening.png", "face", "listening", "neutral", 0.15, 0.72, "Listening…"),
    ("tony-thinking.png", "face", "thinking", "thinking", 0.08, 1.05, "Tony is thinking…"),
    ("tony-speaking.png", "face", "speaking", "happy", 0.82, 1.35, "The desk lamp is on."),
    ("orb-listening.png", "orb", "listening", "neutral", 0.15, 1.35, "Listening…"),
    ("orb-speaking.png", "orb", "speaking", "happy", 0.9, 1.35, "Hello from Tony."),
]


def render_all(destinations: list[Path]) -> list[Path]:
    pygame.init()
    pygame.display.set_mode((800, 480))
    written: list[Path] = []
    envelope = [0.15, 0.4, 0.75, 0.95, 0.6, 0.35, 0.8, 0.5, 0.25, 0.7] * 6
    for name, style, state, mood, amplitude, when, caption in PREVIEWS:
        scene = Scene(style)
        scene.time = when
        surface = pygame.Surface((800, 480))
        scene.render(
            surface,
            state=state,
            mood=mood,
            amplitude=amplitude,
            envelope=envelope,
            muted=False,
            connected=True,
            caption=caption,
            recording=state == "listening",
        )
        for dest in destinations:
            dest.mkdir(parents=True, exist_ok=True)
            path = dest / name
            pygame.image.save(surface, str(path))
            written.append(path)
    pygame.quit()
    return written


def main() -> None:
    destinations = [
        Path("/opt/cursor/artifacts"),
        ROOT.parent / "docs" / "previews",
    ]
    paths = render_all(destinations)
    for path in paths:
        print(path)


if __name__ == "__main__":
    main()
