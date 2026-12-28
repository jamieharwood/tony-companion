"""Compose HUD + avatar, including style crossfades."""

from __future__ import annotations

import pygame

from tony_companion.ui.face import FaceAvatar
from tony_companion.ui.hud import Hud
from tony_companion.ui.layout import HEIGHT, WIDTH
from tony_companion.ui.orb import OrbAvatar
from tony_companion.ui.theme import BG, TONY_BLACK


class Scene:
    def __init__(self, style: str = "face") -> None:
        self.style = style if style in {"face", "orb"} else "face"
        self.face = FaceAvatar()
        self.orb = OrbAvatar()
        self.hud = Hud()
        self.crossfade = 1.0
        self.previous_style = self.style
        self.time = 0.0

    def set_style(self, style: str) -> None:
        if style not in {"face", "orb"} or style == self.style:
            return
        self.previous_style = self.style
        self.style = style
        self.crossfade = 0.0

    def toggle_style(self) -> str:
        self.set_style("orb" if self.style == "face" else "face")
        return self.style

    def update(self, dt: float) -> None:
        self.time += dt
        self.face.update(dt)
        if self.crossfade < 1.0:
            self.crossfade = min(1.0, self.crossfade + dt * 3.2)

    def render(
        self,
        surface: pygame.Surface,
        *,
        state: str,
        mood: str,
        amplitude: float,
        envelope: list[float],
        muted: bool,
        connected: bool,
        caption: str,
        recording: bool,
    ) -> None:
        surface.fill(TONY_BLACK if self.style == "face" else BG)
        current = self._avatar_surface(self.style, state, mood, amplitude, envelope)
        if self.crossfade < 1.0:
            previous = self._avatar_surface(self.previous_style, state, mood, amplitude, envelope)
            previous.set_alpha(int(255 * (1.0 - self.crossfade)))
            current.set_alpha(int(255 * self.crossfade))
            surface.blit(previous, (0, 0))
            surface.blit(current, (0, 0))
        else:
            surface.blit(current, (0, 0))
        self.hud.draw(
            surface,
            muted=muted,
            style=self.style,
            connected=connected,
            state=state,
            caption=caption,
            recording=recording,
        )

    def _avatar_surface(
        self,
        style: str,
        state: str,
        mood: str,
        amplitude: float,
        envelope: list[float],
    ) -> pygame.Surface:
        layer = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        if style == "orb":
            layer.fill((*BG, 255))
            self.orb.draw(
                layer,
                state=state,
                mood=mood,
                amplitude=amplitude,
                envelope=envelope,
                t=self.time,
            )
        else:
            layer.fill((*TONY_BLACK, 255))
            self.face.draw(
                layer,
                state=state,
                mood=mood,
                amplitude=amplitude,
                t=self.time,
                envelope=envelope,
            )
        return layer
