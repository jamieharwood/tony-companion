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
    ("tony-idle.png", "face", "idle", "neutral", 0.0, 2.71, "Tap Talk or the avatar to speak with Tony."),
    ("tony-listening.png", "face", "listening", "neutral", 0.55, 0.22, "Listening…"),
    ("tony-thinking.png", "face", "thinking", "thinking", 0.08, 0.42, "Tony is thinking…"),
    ("tony-speaking.png", "face", "speaking", "happy", 0.82, 1.18, "The desk lamp is on."),
    ("orb-listening.png", "orb", "listening", "neutral", 0.15, 1.35, "Listening…"),
    ("orb-speaking.png", "orb", "speaking", "happy", 0.9, 1.35, "Hello from Tony."),
]

MOVE_SHOTS = (
    ("hop", "idle", "neutral", 0.0, 2.71, False),
    ("look", "idle", "neutral", 0.0, 5.85, False),
    ("wink", "idle", "neutral", 0.0, 7.95, False),
    ("speak", "speaking", "happy", 0.82, 1.18, False),
)


def _render_scene(
    style: str,
    state: str,
    mood: str,
    amplitude: float,
    when: float,
    caption: str,
    recording: bool,
    speaker_muted: bool = False,
) -> pygame.Surface:
    scene = Scene(style)
    scene.time = when
    scene.face.time = when
    scene.face.state = state
    surface = pygame.Surface((800, 480))
    envelope = [0.15, 0.4, 0.75, 0.95, 0.6, 0.35, 0.8, 0.5, 0.25, 0.7] * 6
    scene.render(
        surface,
        state=state,
        mood=mood,
        amplitude=amplitude,
        envelope=envelope,
        muted=False,
        connected=True,
        caption=caption,
        recording=recording,
        speaker_muted=speaker_muted,
    )
    return surface


def render_all(destinations: list[Path]) -> list[Path]:
    pygame.init()
    pygame.display.set_mode((800, 480))
    written: list[Path] = []
    for name, style, state, mood, amplitude, when, caption in PREVIEWS:
        surface = _render_scene(style, state, mood, amplitude, when, caption, state == "listening")
        for dest in destinations:
            dest.mkdir(parents=True, exist_ok=True)
            path = dest / name
            pygame.image.save(surface, str(path))
            written.append(path)

    muted = _render_scene(
        "face",
        "idle",
        "neutral",
        0.0,
        2.71,
        "Speaker muted. Tony still shows replies.",
        False,
        speaker_muted=True,
    )
    for dest in destinations:
        dest.mkdir(parents=True, exist_ok=True)
        path = dest / "tony-muted.png"
        pygame.image.save(muted, str(path))
        written.append(path)

    sheet = pygame.Surface((800, 480))
    sheet.fill((0, 0, 0))
    font = pygame.font.Font(pygame.font.match_font("dejavusans") or pygame.font.get_default_font(), 16)
    for index, (label, state, mood, amplitude, when, recording) in enumerate(MOVE_SHOTS):
        frame = _render_scene("face", state, mood, amplitude, when, label, recording)
        tile = pygame.transform.smoothscale(frame, (400, 240))
        x = (index % 2) * 400
        y = (index // 2) * 240
        sheet.blit(tile, (x, y))
        tag = font.render(label, True, (232, 238, 246))
        sheet.blit(tag, (x + 12, y + 10))
    for dest in destinations:
        dest.mkdir(parents=True, exist_ok=True)
        path = dest / "tony-moves-sheet.png"
        pygame.image.save(sheet, str(path))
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
