"""Sci-fi orb / reactive waveform avatar."""

from __future__ import annotations

import math

import pygame

from tony_companion.ui.layout import AVATAR_CENTER
from tony_companion.ui.theme import mood_color, state_color


class OrbAvatar:
    def draw(
        self,
        surface: pygame.Surface,
        *,
        state: str,
        mood: str,
        amplitude: float,
        envelope: list[float],
        t: float,
    ) -> None:
        cx, cy = AVATAR_CENTER
        accent = mood_color(mood)
        ring = state_color(state)
        breath = 1.0 + 0.035 * math.sin(t * 1.6)
        if state == "listening":
            breath = 1.0 + 0.05 * math.sin(t * 6.0)
        if state == "thinking":
            breath = 1.0 + 0.04 * math.sin(t * 3.4)

        for index, radius in enumerate((136, 112, 88, 64)):
            pulse = breath + 0.02 * math.sin(t * 2.0 + index)
            width = 2 if index else 3
            color = ring if index % 2 == 0 else accent
            pygame.draw.circle(surface, color, (cx, cy), int(radius * pulse), width)

        self._draw_arcs(surface, cx, cy, t, state, accent, ring)
        if state == "listening":
            self._draw_ripples(surface, cx, cy, t, accent)
        if state == "thinking":
            self._draw_orbiters(surface, cx, cy, t, accent)
        if state == "speaking":
            self._draw_waveform(surface, cx, cy, envelope, amplitude, accent, t)
        else:
            core = 28 + int(6 * math.sin(t * 2.2))
            pygame.draw.circle(surface, accent, (cx, cy), core)
            pygame.draw.circle(surface, (12, 18, 26), (cx, cy), max(8, core - 12))

        if state == "error":
            pygame.draw.circle(surface, state_color("error"), (cx, cy), 136, 4)

    def _draw_arcs(
        self,
        surface: pygame.Surface,
        cx: int,
        cy: int,
        t: float,
        state: str,
        accent: tuple[int, int, int],
        ring: tuple[int, int, int],
    ) -> None:
        speed = 0.8 if state == "idle" else 1.8 if state == "thinking" else 1.2
        for i, radius in enumerate((124, 98)):
            start = t * speed + i
            rect = pygame.Rect(0, 0, radius * 2, radius * 2)
            rect.center = (cx, cy)
            pygame.draw.arc(surface, accent if i == 0 else ring, rect, start, start + 1.1, 4)
            pygame.draw.arc(surface, ring, rect, start + math.pi, start + math.pi + 0.8, 3)

    def _draw_ripples(self, surface: pygame.Surface, cx: int, cy: int, t: float, accent: tuple[int, int, int]) -> None:
        for i in range(3):
            phase = (t * 1.4 + i * 0.33) % 1.0
            radius = int(136 - phase * 82)
            pygame.draw.circle(surface, accent, (cx, cy), radius, 2)

    def _draw_orbiters(self, surface: pygame.Surface, cx: int, cy: int, t: float, accent: tuple[int, int, int]) -> None:
        for i in range(3):
            angle = t * 2.4 + i * (2 * math.pi / 3)
            x = int(cx + math.cos(angle) * 78)
            y = int(cy + math.sin(angle) * 78)
            pygame.draw.circle(surface, accent, (x, y), 7)

    def _draw_waveform(
        self,
        surface: pygame.Surface,
        cx: int,
        cy: int,
        envelope: list[float],
        amplitude: float,
        accent: tuple[int, int, int],
        t: float,
    ) -> None:
        points = 48
        radius = 54
        values = envelope or [amplitude]
        for i in range(points):
            sample = values[int((i / points) * max(1, len(values) - 1))]
            mag = 10 + sample * 46 + amplitude * 10
            angle = (i / points) * 2 * math.pi + t * 0.4
            x1 = cx + math.cos(angle) * radius
            y1 = cy + math.sin(angle) * radius
            x2 = cx + math.cos(angle) * (radius + mag)
            y2 = cy + math.sin(angle) * (radius + mag)
            pygame.draw.line(surface, accent, (x1, y1), (x2, y2), 3)
        pygame.draw.circle(surface, accent, (cx, cy), 22 + int(amplitude * 10))
