"""Touch HUD: mute, style, status, captions, and talk button."""

from __future__ import annotations

import pygame

from tony_companion.ui.layout import CAPTION_RECT, MUTE_RECT, STATUS_DOT, STYLE_RECT, TALK_RECT
from tony_companion.ui.theme import ACCENT, MUTED, PANEL, PILL, PILL_ACTIVE, TEXT, state_color


def _font(size: int) -> pygame.font.Font:
    path = pygame.font.match_font("dejavusans") or pygame.font.get_default_font()
    return pygame.font.Font(path, size)


def style_pill_label(style: str) -> str:
    return "Tony" if style == "face" else "Orb"


class Hud:
    def __init__(self) -> None:
        self.small = None
        self.medium = None

    def ensure_fonts(self) -> None:
        if self.small is None:
            self.small = _font(16)
            self.medium = _font(20)

    def draw(
        self,
        surface: pygame.Surface,
        *,
        muted: bool,
        style: str,
        connected: bool,
        state: str,
        caption: str,
        recording: bool,
    ) -> None:
        self.ensure_fonts()
        assert self.small is not None and self.medium is not None
        self._pill(surface, MUTE_RECT, "Muted" if muted else "Mic on", active=muted)
        self._pill(surface, STYLE_RECT, style_pill_label(style), active=True)
        color = ACCENT if connected else (255, 107, 107)
        pygame.draw.circle(surface, color, (STATUS_DOT[0], STATUS_DOT[1]), STATUS_DOT[2])
        status = self.small.render("Online" if connected else "Offline", True, MUTED)
        surface.blit(status, (164, 22))

        caption_rect = pygame.Rect(*CAPTION_RECT)
        pygame.draw.rect(surface, PANEL, caption_rect, border_radius=12)
        text = caption or self._default_caption(state, recording)
        rendered = self.small.render(text[:78], True, TEXT)
        surface.blit(rendered, (caption_rect.x + 14, caption_rect.y + 12))

        talk_rect = pygame.Rect(*TALK_RECT)
        talk_color = state_color("listening") if recording else PILL_ACTIVE
        pygame.draw.rect(surface, talk_color, talk_rect, border_radius=18)
        label = "Send" if recording else "Talk"
        talk_text = self.medium.render(label, True, TEXT)
        surface.blit(talk_text, talk_text.get_rect(center=talk_rect.center))

    def _pill(self, surface: pygame.Surface, rect: tuple[int, int, int, int], label: str, active: bool) -> None:
        assert self.small is not None
        box = pygame.Rect(*rect)
        pygame.draw.rect(surface, PILL_ACTIVE if active else PILL, box, border_radius=16)
        text = self.small.render(label, True, TEXT)
        surface.blit(text, text.get_rect(center=box.center))

    def _default_caption(self, state: str, recording: bool) -> str:
        if recording or state == "listening":
            return "Listening…"
        if state == "thinking":
            return "Tony is thinking…"
        if state == "speaking":
            return "Tony is speaking…"
        if state == "error":
            return "Something went wrong. Tap Talk to retry."
        return "Tap Talk or the avatar to speak with Tony."
