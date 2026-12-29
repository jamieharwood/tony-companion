"""Touch HUD: mute, style, status, captions, and talk button."""

from __future__ import annotations

import pygame

from tony_companion.ui import theme
from tony_companion.ui.layout import (
    CAPTION_RECT,
    MUTE_RECT,
    SPEAKER_MUTE_RECT,
    STATUS_DOT,
    STYLE_RECT,
    TALK_RECT,
)
from tony_companion.ui.avatar_spec import NAME
from tony_companion.ui.theme import MUTED, PANEL, PILL, SPEAKER_MUTED, TEXT


def _font(size: int) -> pygame.font.Font:
    path = pygame.font.match_font("dejavusans") or pygame.font.get_default_font()
    return pygame.font.Font(path, size)


def style_pill_label(style: str, assistant_name: str = NAME) -> str:
    return assistant_name if style == "face" else "Orb"


class Hud:
    def __init__(self, assistant_name: str = NAME) -> None:
        self.assistant_name = assistant_name or NAME
        self.small = None
        self.medium = None
        self._text_cache: dict[tuple[int, str, tuple[int, int, int]], pygame.Surface] = {}
        self._pill_cache: dict[tuple[tuple[int, int, int, int], str, bool], pygame.Surface] = {}
        self._talk_cache: dict[tuple[str, bool], pygame.Surface] = {}
        self._speaker_mute_cache: dict[bool, pygame.Surface] = {}
        self._caption_panel: pygame.Surface | None = None

    def ensure_fonts(self) -> None:
        if self.small is None:
            self.small = _font(16)
            self.medium = _font(20)

    def _text(self, font: pygame.font.Font, label: str, color: tuple[int, int, int]) -> pygame.Surface:
        key = (id(font), label, color)
        cached = self._text_cache.get(key)
        if cached is None:
            cached = font.render(label, True, color)
            self._text_cache[key] = cached
        return cached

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
        speaker_muted: bool = False,
    ) -> None:
        self.ensure_fonts()
        assert self.small is not None and self.medium is not None
        self._pill(surface, MUTE_RECT, "Mic muted" if muted else "Mic on", active=muted)
        self._pill(surface, STYLE_RECT, style_pill_label(style, self.assistant_name), active=True)
        color = theme.ACCENT if connected else theme.state_color("error")
        pygame.draw.circle(surface, color, (STATUS_DOT[0], STATUS_DOT[1]), STATUS_DOT[2])
        status = self._text(self.small, "Online" if connected else "Offline", MUTED)
        surface.blit(status, (164, 22))

        caption_rect = pygame.Rect(*CAPTION_RECT)
        if self._caption_panel is None:
            panel = pygame.Surface((caption_rect.w, caption_rect.h), pygame.SRCALPHA)
            pygame.draw.rect(panel, PANEL, panel.get_rect(), border_radius=12)
            self._caption_panel = panel
        surface.blit(self._caption_panel, caption_rect.topleft)
        text = caption or self._default_caption(state, recording)
        rendered = self._text(self.small, text[:78], TEXT)
        surface.blit(rendered, (caption_rect.x + 14, caption_rect.y + 12))

        mute_rect = pygame.Rect(*SPEAKER_MUTE_RECT)
        surface.blit(self._speaker_mute_button(speaker_muted), mute_rect.topleft)

        talk_rect = pygame.Rect(*TALK_RECT)
        talk = self._talk_button(recording)
        surface.blit(talk, talk_rect.topleft)

    def _pill(self, surface: pygame.Surface, rect: tuple[int, int, int, int], label: str, active: bool) -> None:
        assert self.small is not None
        key = (rect, label, active)
        cached = self._pill_cache.get(key)
        if cached is None:
            box = pygame.Rect(*rect)
            cached = pygame.Surface((box.w, box.h), pygame.SRCALPHA)
            pygame.draw.rect(cached, theme.PILL_ACTIVE if active else PILL, cached.get_rect(), border_radius=16)
            text = self._text(self.small, label, TEXT)
            cached.blit(text, text.get_rect(center=cached.get_rect().center))
            self._pill_cache[key] = cached
        surface.blit(cached, (rect[0], rect[1]))

    def _talk_button(self, recording: bool) -> pygame.Surface:
        assert self.medium is not None
        label = "Send" if recording else "Talk"
        key = (label, recording)
        cached = self._talk_cache.get(key)
        if cached is None:
            talk_rect = pygame.Rect(*TALK_RECT)
            cached = pygame.Surface((talk_rect.w, talk_rect.h), pygame.SRCALPHA)
            talk_color = theme.state_color("listening") if recording else theme.PILL_ACTIVE
            pygame.draw.rect(cached, talk_color, cached.get_rect(), border_radius=18)
            talk_text = self._text(self.medium, label, TEXT)
            cached.blit(talk_text, talk_text.get_rect(center=cached.get_rect().center))
            self._talk_cache[key] = cached
        return cached

    def _speaker_mute_button(self, speaker_muted: bool) -> pygame.Surface:
        assert self.medium is not None
        cached = self._speaker_mute_cache.get(speaker_muted)
        if cached is None:
            mute_rect = pygame.Rect(*SPEAKER_MUTE_RECT)
            cached = pygame.Surface((mute_rect.w, mute_rect.h), pygame.SRCALPHA)
            color = SPEAKER_MUTED if speaker_muted else PILL
            pygame.draw.rect(cached, color, cached.get_rect(), border_radius=18)
            label = "Muted" if speaker_muted else "Mute"
            mute_text = self._text(self.medium, label, TEXT)
            cached.blit(mute_text, mute_text.get_rect(center=cached.get_rect().center))
            self._speaker_mute_cache[speaker_muted] = cached
        return cached

    def _default_caption(self, state: str, recording: bool) -> str:
        if recording or state == "listening":
            return "Listening…"
        if state == "thinking":
            return f"{self.assistant_name} is thinking…"
        if state == "speaking":
            return f"{self.assistant_name} is speaking…"
        if state == "error":
            return "Something went wrong. Tap Talk to retry."
        return f"Tap Talk or the avatar to speak with {self.assistant_name}."
