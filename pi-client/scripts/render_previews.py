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
from PIL import Image  # noqa: E402

from tony_companion.ui.scene import Scene  # noqa: E402
from tony_companion.ui.theme import apply_theme  # noqa: E402

PREVIEW_THEME = os.environ.get("AVATAR_THEME", "purple")
PREVIEW_NAME = os.environ.get("ASSISTANT_NAME") or ("Jarvis" if PREVIEW_THEME == "purple" else "Tony")

PREVIEWS = [
    ("tony-idle.png", "face", "idle", "neutral", 0.0, 2.71, f"Tap Talk or the avatar to speak with {PREVIEW_NAME}."),
    ("tony-listening.png", "face", "listening", "neutral", 0.55, 0.22, "Listening…"),
    ("tony-thinking.png", "face", "thinking", "thinking", 0.08, 0.42, f"{PREVIEW_NAME} is thinking…"),
    ("tony-speaking.png", "face", "speaking", "happy", 0.82, 1.18, "The desk lamp is on."),
    ("orb-listening.png", "orb", "listening", "neutral", 0.15, 1.35, "Listening…"),
    ("orb-speaking.png", "orb", "speaking", "happy", 0.9, 1.35, f"Hello from {PREVIEW_NAME}."),
]

MOVE_SHOTS = (
    ("slide", "idle", "neutral", 0.0, 7.2, False),
    ("spin", "idle", "neutral", 0.0, 10.9, False),
    ("flip", "idle", "neutral", 0.0, 14.3, False),
    ("speak", "speaking", "happy", 0.82, 1.18, False),
)

GIF_CLIPS = (
    ("idle", "neutral", 0.0, 4.6, 16.0, False),
    ("listening", "neutral", 0.45, 0.0, 1.4, True),
    ("thinking", "thinking", 0.08, 0.0, 2.2, False),
    ("speaking", "happy", 0.82, 0.0, 2.0, False),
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
    scene = Scene(style, assistant_name=PREVIEW_NAME)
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
    apply_theme(PREVIEW_THEME)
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
        f"Speaker muted. {PREVIEW_NAME} still shows replies.",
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

    gif_frames: list[pygame.Surface] = []
    dt = 1.0 / 15.0
    for state, mood, amplitude, start, duration, recording in GIF_CLIPS:
        scene = Scene("face", assistant_name=PREVIEW_NAME)
        scene.face.state = state
        scene.face.mood = mood
        if state == "listening":
            scene.face.impulse_age = 0.0
        if mood == "happy" and state == "speaking":
            scene.face.happy_flip_age = 0.0
        steps = max(1, int(duration / dt))
        for step in range(steps):
            when = start + step * dt
            scene.time = when
            scene.face.time = when
            scene.face.impulse_age = (0.0 + step * dt) if state == "listening" else 99.0
            if mood == "happy" and state == "speaking":
                scene.face.happy_flip_age = step * dt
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
                caption=state,
                recording=recording,
            )
            gif_frames.append(surface.copy())
    if gif_frames:
        pil_frames = []
        for frame in gif_frames:
            raw = pygame.image.tostring(frame, "RGB")
            pil_frames.append(Image.frombytes("RGB", frame.get_size(), raw))
        for dest in destinations:
            dest.mkdir(parents=True, exist_ok=True)
            path = dest / "tony-lively-moves.gif"
            pil_frames[0].save(
                path,
                save_all=True,
                append_images=pil_frames[1:],
                duration=int(dt * 1000),
                loop=0,
                optimize=True,
            )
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
