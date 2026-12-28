"""Expressive animated companion face."""

from __future__ import annotations

import math

import pygame

from tony_companion.ui.layout import AVATAR_CENTER
from tony_companion.ui.theme import TEXT, mood_color, state_color


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


class FaceAvatar:
    def __init__(self) -> None:
        self.blink = 0.0
        self.next_blink = 2.4
        self.gaze_t = 0.0

    def update(self, dt: float) -> None:
        self.gaze_t += dt
        self.next_blink -= dt
        if self.blink > 0:
            self.blink = max(0.0, self.blink - dt * 8.0)
        elif self.next_blink <= 0:
            self.blink = 1.0
            self.next_blink = 2.2 + (math.sin(self.gaze_t * 1.7) + 1.0) * 0.8

    def draw(
        self,
        surface: pygame.Surface,
        *,
        state: str,
        mood: str,
        amplitude: float,
        t: float,
    ) -> None:
        cx, cy = AVATAR_CENTER
        accent = mood_color(mood)
        ring = state_color(state)
        pygame.draw.circle(surface, (18, 28, 40), (cx, cy), 138)
        pygame.draw.circle(surface, ring, (cx, cy), 138, 3)
        pygame.draw.circle(surface, (28, 40, 56), (cx, cy), 122)

        gaze_x = int(math.sin(self.gaze_t * 0.7) * (6 if state == "idle" else 2))
        gaze_y = int(math.cos(self.gaze_t * 0.5) * (3 if state == "idle" else 1))
        if state == "thinking":
            gaze_x, gaze_y = 8, -6
        elif state == "listening":
            gaze_x, gaze_y = 0, 0
        elif state == "error":
            gaze_x, gaze_y = 0, 4

        eye_y = cy - 28
        left = (cx - 46 + gaze_x, eye_y + gaze_y)
        right = (cx + 46 + gaze_x, eye_y + gaze_y)
        openness = 1.0 - self.blink
        if state == "listening":
            openness *= 1.08
        if state == "error":
            openness *= 0.72
        self._draw_eye(surface, left, openness, accent, state, mood)
        self._draw_eye(surface, right, openness, accent, state, mood)
        self._draw_brows(surface, cx, cy, state, mood, accent)
        self._draw_mouth(surface, cx, cy + 52, state, amplitude, accent)

        if mood == "happy" or state == "speaking":
            pygame.draw.circle(surface, accent, (cx - 78, cy + 18), 10)
            pygame.draw.circle(surface, accent, (cx + 78, cy + 18), 10)

    def _draw_eye(
        self,
        surface: pygame.Surface,
        center: tuple[int, int],
        openness: float,
        accent: tuple[int, int, int],
        state: str,
        mood: str,
    ) -> None:
        width, height = 34, max(3, int(28 * _clamp(openness, 0.08, 1.15)))
        if state == "thinking" or mood == "thinking":
            height = max(3, int(height * 0.7))
        rect = pygame.Rect(0, 0, width, height)
        rect.center = center
        pygame.draw.ellipse(surface, (236, 244, 252), rect)
        if openness > 0.25:
            pupil = pygame.Rect(0, 0, 12, max(4, int(14 * openness)))
            pupil.center = (center[0], center[1] + 1)
            pygame.draw.ellipse(surface, (16, 22, 30), pupil)
            highlight = (center[0] - 3, center[1] - 3)
            pygame.draw.circle(surface, accent, highlight, 2)

    def _draw_brows(
        self,
        surface: pygame.Surface,
        cx: int,
        cy: int,
        state: str,
        mood: str,
        accent: tuple[int, int, int],
    ) -> None:
        lift = 0
        tilt = 0
        if state == "listening":
            lift = -8
        elif state == "thinking" or mood == "thinking":
            lift = -4
            tilt = 8
        elif state == "error" or mood == "alert":
            lift = 4
            tilt = -10
        elif mood == "happy":
            lift = -6
        color = TEXT
        pygame.draw.line(surface, color, (cx - 68, cy - 58 + lift + tilt), (cx - 24, cy - 62 + lift), 5)
        pygame.draw.line(surface, color, (cx + 24, cy - 62 + lift), (cx + 68, cy - 58 + lift + tilt), 5)
        pygame.draw.circle(surface, accent, (cx, cy - 108), 5)

    def _draw_mouth(
        self,
        surface: pygame.Surface,
        cx: int,
        cy: int,
        state: str,
        amplitude: float,
        accent: tuple[int, int, int],
    ) -> None:
        amp = _clamp(amplitude, 0.0, 1.0)
        if state == "speaking":
            width = 54 + int(amp * 18)
            height = 8 + int(amp * 36)
            rect = pygame.Rect(0, 0, width, height)
            rect.center = (cx, cy)
            pygame.draw.ellipse(surface, (20, 16, 22), rect)
            pygame.draw.ellipse(surface, accent, rect, 2)
            if amp > 0.15:
                inner = rect.inflate(-10, -8)
                pygame.draw.ellipse(surface, (90, 40, 56), inner)
            return
        if state == "listening":
            pygame.draw.arc(surface, accent, pygame.Rect(cx - 22, cy - 8, 44, 24), math.pi, 2 * math.pi, 3)
            return
        if state == "thinking":
            pygame.draw.circle(surface, accent, (cx + 10, cy), 5, 2)
            return
        if state == "error":
            pygame.draw.arc(surface, accent, pygame.Rect(cx - 26, cy, 52, 22), 0, math.pi, 3)
            return
        pygame.draw.arc(surface, accent, pygame.Rect(cx - 28, cy - 10, 56, 28), math.pi, 2 * math.pi, 3)
