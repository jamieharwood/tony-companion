"""Compose HUD + avatar, including style crossfades."""

from __future__ import annotations

import pygame

from tony_companion.ui.avatar_spec import DEFAULT_ANIMATION_LEVEL, NAME
from tony_companion.ui.face import FaceAvatar
from tony_companion.ui.hud import Hud
from tony_companion.ui.layout import HEIGHT, WIDTH
from tony_companion.ui.orb import OrbAvatar
from tony_companion.ui.theme import BG, TONY_BLACK


class Scene:
    def __init__(
        self,
        style: str = "face",
        assistant_name: str = NAME,
        animation_level: str = DEFAULT_ANIMATION_LEVEL,
    ) -> None:
        self.style = style if style in {"face", "orb"} else "face"
        self.face = FaceAvatar(animation_level=animation_level)
        self.orb = OrbAvatar()
        self.hud = Hud(assistant_name=assistant_name)
        self.crossfade = 1.0
        self.previous_style = self.style
        self.time = 0.0
        self._face_layer: pygame.Surface | None = None
        self._orb_layer: pygame.Surface | None = None

    def set_style(self, style: str) -> None:
        if style not in {"face", "orb"} or style == self.style:
            return
        self.previous_style = self.style
        self.style = style
        self.crossfade = 0.0

    def toggle_style(self) -> str:
        self.set_style("orb" if self.style == "face" else "face")
        return self.style

    def update(self, dt: float, state: str = "idle", amplitude: float = 0.0, mood: str = "neutral") -> None:
        self.time += dt
        self.face.update(dt, state=state, amplitude=amplitude, mood=mood)
        if self.crossfade < 1.0:
            self.crossfade = min(1.0, self.crossfade + dt * 4.6)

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
        speaker_muted: bool = False,
    ) -> None:
        surface.fill(TONY_BLACK if self.style == "face" else BG)
        if self.crossfade < 1.0:
            previous = self._avatar_surface(self.previous_style, state, mood, amplitude, envelope)
            current = self._avatar_surface(self.style, state, mood, amplitude, envelope)
            previous.set_alpha(int(255 * (1.0 - self.crossfade)))
            current.set_alpha(int(255 * self.crossfade))
            surface.blit(previous, (0, 0))
            surface.blit(current, (0, 0))
            previous.set_alpha(255)
            current.set_alpha(255)
        elif self.style == "orb":
            surface.fill(BG)
            self.orb.draw(
                surface,
                state=state,
                mood=mood,
                amplitude=amplitude,
                envelope=envelope,
                t=self.time,
            )
        else:
            self.face.draw(
                surface,
                state=state,
                mood=mood,
                amplitude=amplitude,
                t=self.time,
                envelope=envelope,
            )
        self.hud.draw(
            surface,
            muted=muted,
            style=self.style,
            connected=connected,
            state=state,
            caption=caption,
            recording=recording,
            speaker_muted=speaker_muted,
        )

    def _avatar_surface(
        self,
        style: str,
        state: str,
        mood: str,
        amplitude: float,
        envelope: list[float],
    ) -> pygame.Surface:
        if style == "orb":
            if self._orb_layer is None:
                self._orb_layer = self._make_layer()
            layer = self._orb_layer
            layer.fill(BG)
            self.orb.draw(
                layer,
                state=state,
                mood=mood,
                amplitude=amplitude,
                envelope=envelope,
                t=self.time,
            )
            return layer
        if self._face_layer is None:
            self._face_layer = self._make_layer()
        layer = self._face_layer
        layer.fill(TONY_BLACK)
        self.face.draw(
            layer,
            state=state,
            mood=mood,
            amplitude=amplitude,
            t=self.time,
            envelope=envelope,
        )
        return layer

    def _make_layer(self) -> pygame.Surface:
        layer = pygame.Surface((WIDTH, HEIGHT))
        try:
            return layer.convert()
        except pygame.error:
            return layer
