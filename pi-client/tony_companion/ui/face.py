"""Animated Jarvis avatar matching the purple reference silhouette."""

from __future__ import annotations

import math

import pygame
import pygame.gfxdraw

from tony_companion.ui import theme
from tony_companion.ui.avatar_spec import (
    ALERT_TINT,
    BODY_CONTOUR,
    BODY_SIZE,
    DEFAULT_ANIMATION_LEVEL,
    EYE_COLOR,
    FLIP_DURATION,
    GLOW_RADIUS,
    HAPPY_FLIP_DURATION,
    IDLE_CYCLE,
    IDLE_MOVES,
    IMPULSE_DURATION,
    LEFT_EYE,
    RIGHT_EYE,
    SLIDE_DURATION,
    SPIN_DURATION,
    WAKE_SPIN_DURATION,
)
from tony_companion.ui.layout import AVATAR_CENTER

ANIMATION_LEVELS = ("off", "calm", "pi3", "rich")
_ANIMATION_ALIASES = {
    "full": "rich",
    "high": "rich",
    "on": "rich",
    "lively": "rich",
    "pi5": "rich",
    "1": "rich",
    "true": "rich",
    "pi-3": "pi3",
    "pi_3": "pi3",
    "low": "pi3",
    "reduced": "calm",
    "minimal": "calm",
    "none": "off",
    "0": "off",
    "false": "off",
    "disabled": "off",
}


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = _clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _rotate(x: float, y: float, angle: float) -> tuple[float, float]:
    cosine = math.cos(angle)
    sine = math.sin(angle)
    return x * cosine - y * sine, x * sine + y * cosine


def resolve_animation_level(value: str | None) -> str:
    raw = (value or DEFAULT_ANIMATION_LEVEL).strip().lower() or DEFAULT_ANIMATION_LEVEL
    raw = _ANIMATION_ALIASES.get(raw, raw)
    if raw in ANIMATION_LEVELS:
        return raw
    return DEFAULT_ANIMATION_LEVEL


def motion_gain(level: str) -> float:
    resolved = resolve_animation_level(level)
    if resolved == "off":
        return 0.0
    if resolved == "calm":
        return 0.38
    if resolved == "pi3":
        return 0.78
    return 1.0


def rich_fx_enabled(level: str) -> bool:
    return resolve_animation_level(level) == "rich"


def _ease_in_out(u: float) -> float:
    return _smoothstep(0.0, 1.0, _clamp(u, 0.0, 1.0))


def spin_turns(u: float, turns: float = 1.0) -> float:
    """Eased rotation in radians for a trick that starts and ends at rest."""
    return _ease_in_out(u) * turns * math.tau


def flip_scale(u: float) -> float:
    """Card-flip scale: 1 → edge-on → mirrored → edge-on → 1."""
    return math.cos(_ease_in_out(u) * math.tau)


def _lerp_angle(current: float, target: float, alpha: float) -> float:
    delta = (target - current + math.pi) % math.tau - math.pi
    return current + delta * alpha


def idle_move_at(t: float) -> tuple[str, float]:
    """Return the active idle mini-move and seconds into that move."""
    phase = t % IDLE_CYCLE
    for name, start, end in IDLE_MOVES:
        if start <= phase < end:
            return name, phase - start
    return "breathe", 0.0


def blink_curve(u: float) -> float:
    """u in 0..1 over a blink; 0 open, 1 shut."""
    u = _clamp(u, 0.0, 1.0)
    if u < 0.42:
        return _smoothstep(0.0, 0.42, u)
    return 1.0 - _smoothstep(0.42, 1.0, u)


def blink_amount(t: float) -> float:
    """Idle blink envelope, including double-blinks."""
    move, local = idle_move_at(t)
    if move == "double_blink":
        if local < 0.12:
            return blink_curve(local / 0.12)
        if 0.18 <= local < 0.30:
            return blink_curve((local - 0.18) / 0.12)
        return 0.0
    # Occasional quick blink during breathe / look.
    cycle = t % 2.35
    if cycle > 2.22:
        return blink_curve((cycle - 2.22) / 0.13)
    return 0.0


def idle_look(t: float) -> tuple[float, float]:
    """Curious idle gaze used by look-around mini-moves."""
    move, local = idle_move_at(t)
    if move != "look":
        sway = math.sin(t * 1.7) * 0.12
        return sway, math.sin(t * 1.1) * 0.06
    keys = (
        (0.0, 0.0, 0.0),
        (0.28, -1.0, 0.08),
        (0.85, -1.0, 0.08),
        (1.15, 1.0, -0.06),
        (1.70, 1.0, -0.06),
        (1.95, 0.12, -0.95),
        (2.30, 0.12, -0.95),
        (2.60, 0.0, 0.0),
    )
    for index in range(len(keys) - 1):
        t0, x0, y0 = keys[index]
        t1, x1, y1 = keys[index + 1]
        if t0 <= local <= t1:
            u = _smoothstep(t0, t1, local)
            return _lerp(x0, x1, u), _lerp(y0, y1, u)
    return 0.0, 0.0


def impulse_pose(age: float) -> tuple[float, float, float]:
    """Hop (px), extra scale_x, extra scale_y for a state-change pop."""
    if age < 0.0 or age >= IMPULSE_DURATION:
        return 0.0, 0.0, 0.0
    u = age / IMPULSE_DURATION
    hop = math.sin(u * math.pi) * (1.0 - 0.35 * u) * 26.0
    squash = math.sin(u * math.pi * 2.0) * (1.0 - u) * 0.16
    return hop, squash, -squash


def compute_pose(
    state: str,
    mood: str,
    amplitude: float,
    t: float,
    *,
    impulse_age: float = 99.0,
    animation_level: str = DEFAULT_ANIMATION_LEVEL,
    happy_flip_age: float = 99.0,
) -> dict[str, float | str]:
    """Time-based Tony pose used by the renderer and unit tests."""
    level = resolve_animation_level(animation_level)
    gain = motion_gain(level)
    amp = _clamp(amplitude, 0.0, 1.0)
    breath = math.sin(t * 3.15)
    scale_x = 1.0 + 0.045 * breath
    scale_y = 1.0 - 0.045 * breath
    x = math.sin(t * 1.85) * 4.0 * max(gain, 0.35 if level in {"calm", "pi3"} else 0.0)
    y = math.sin(t * 2.55) * 8.0 * max(gain, 0.35 if level in {"calm", "pi3"} else 0.0)
    angle = math.sin(t * 1.35) * math.radians(6.0) * max(gain, 0.45 if level in {"calm", "pi3"} else 0.0)
    gaze_x, gaze_y = idle_look(t)
    eye_open = 1.0 - blink_amount(t)
    eye_wide = 1.0
    grow = 1.0
    wink = 0.0  # 0 none, <0 left, >0 right
    eye_style = "capsule"
    move = "state"
    flipping = False

    if state == "listening":
        hop = abs(math.sin(t * 9.4)) * (7.0 + 4.0 * gain)
        y = -16.0 - hop + math.sin(t * 11.0) * 2.0
        grow = 1.08
        angle = math.radians(-12.0) + math.sin(t * 8.6) * math.radians(4.0 + 8.0 * gain)
        gaze_x = math.sin(t * 5.4) * 0.22
        gaze_y = -0.28 + math.sin(t * 6.2) * 0.08
        eye_wide = 1.22
        eye_open = max(eye_open, 0.94)
        squash = 0.07 * amp * math.sin(t * 14.0)
        scale_x += squash
        scale_y -= squash
        x = math.sin(t * 3.4) * (6.0 + 22.0 * gain)
        if gain > 0.0 and impulse_age < WAKE_SPIN_DURATION:
            spin_u = impulse_age / WAKE_SPIN_DURATION
            angle += spin_turns(spin_u, 1.0 if level in {"rich", "pi3"} else 0.5)
            y -= math.sin(spin_u * math.pi) * 18.0 * gain
            move = "listen_spin"
        else:
            move = "listen"
    elif state == "thinking":
        orbit = t * (1.7 + 0.7 * gain)
        radius_x = 12.0 + (26.0 if level == "rich" else 22.0) * gain
        radius_y = 7.0 + (14.0 if level == "rich" else 12.0) * gain
        x = math.cos(orbit) * radius_x
        y = math.sin(orbit) * radius_y + math.sin(t * 4.4) * (4.0 + 6.0 * gain)
        sway = math.sin(t * 2.55)
        angle = sway * math.radians(23.0 + 10.0 * gain) + math.sin(orbit) * math.radians(16.0 * gain)
        scan = math.sin(t * 3.1)
        gaze_x = 0.72 * scan
        gaze_y = -0.82 + 0.12 * math.sin(t * 4.6)
        eye_open *= 0.9
        squash = 0.08 * math.sin(t * 5.2)
        scale_x += squash
        scale_y -= squash
        move = "think"
    elif state == "speaking":
        bounce = 0.45 + 0.55 * amp
        pulse = 0.5 + 0.5 * math.sin(t * 14.0)
        y = math.sin(t * 13.5) * (5.0 + 12.0 * amp + 4.0 * gain) - 8.0 * amp
        y -= abs(math.sin(t * 9.0)) * 6.0 * amp * gain
        squash = (0.13 + 0.03 * gain) * amp * math.sin(t * 15.0)
        scale_x += squash
        scale_y -= squash
        grow = 1.0 + (0.07 + 0.05 * gain) * bounce + 0.05 * amp * pulse * gain
        angle = math.sin(t * 11.2) * math.radians(14.0 + 6.0 * amp + 10.0 * gain)
        x = math.sin(t * 4.6) * (4.0 + 18.0 * gain)
        gaze_x = math.sin(t * 3.4) * 0.12
        gaze_y = 0.05 * amp
        eye_wide = 1.06 + 0.16 * amp
        talk_phase = int(t * 2.4) % 4
        if mood == "happy" and amp < 0.9:
            eye_style = "happy"
        elif amp > 0.78:
            eye_style = "wide"
            eye_wide *= 1.12
        elif talk_phase == 0:
            eye_style = "happy"
        elif talk_phase == 3 and (t * 2.4) % 1.0 > 0.82:
            eye_open = min(eye_open, 0.18)
        move = "speak"
    elif state == "error" or mood == "alert":
        x = math.sin(t * 28.0) * (11.0 + 6.0 * gain)
        y = 4.0 + math.sin(t * 31.0) * 3.0
        angle = math.sin(t * 26.0) * math.radians(24.0 + 8.0 * gain)
        gaze_x, gaze_y = 0.0, 0.22
        eye_open *= 0.48
        eye_wide = 0.86
        eye_style = "squint"
        move = "error"
    else:
        move, local = idle_move_at(t)
        sway_x = math.sin(t * 0.92) * (4.0 + 34.0 * gain)
        x = sway_x
        if move == "breathe":
            y = math.sin(t * 2.7) * (9.0 + 4.0 * gain)
            angle = math.sin(t * 1.5) * math.radians(5.5 + 6.0 * gain)
        elif move == "hop":
            hop_u = _clamp(local / 0.42, 0.0, 1.0)
            hop = math.sin(hop_u * math.pi) * (28.0 + 10.0 * gain) if local < 0.42 else 0.0
            y = -hop + math.sin(t * 2.7) * 4.0
            squash = math.sin(hop_u * math.pi) * 0.14 if local < 0.42 else 0.0
            scale_x += squash
            scale_y -= squash * 1.15
            if 0.42 <= local < 0.62:
                land = (local - 0.42) / 0.20
                scale_x += 0.10 * (1.0 - land)
                scale_y -= 0.12 * (1.0 - land)
        elif move == "slide":
            slide_u = _ease_in_out(local / SLIDE_DURATION)
            slide = 54.0 if level == "rich" else 46.0
            x = _lerp(-slide * max(gain, 0.25), slide * max(gain, 0.25), slide_u)
            y = math.sin(slide_u * math.pi) * -10.0 * gain + math.sin(t * 2.7) * 4.0
            angle = math.sin(slide_u * math.pi) * math.radians(18.0 * gain)
            gaze_x = _lerp(-0.7, 0.7, slide_u)
        elif move == "look":
            angle = gaze_x * math.radians(20.0) + gaze_y * math.radians(-8.0)
            x += gaze_x * (10.0 + 16.0 * gain)
            y += gaze_y * 6.0
        elif move == "spin":
            spin_u = local / SPIN_DURATION
            turns = 1.0 if level in {"rich", "pi3"} else 0.5 if gain > 0.0 else 0.0
            angle = spin_turns(spin_u, turns)
            y = -math.sin(spin_u * math.pi) * 16.0 * gain + math.sin(t * 2.7) * 3.0
            grow = 1.0 + 0.06 * math.sin(spin_u * math.pi) * gain
        elif move == "wink":
            wink = 1.0
            if 0.18 <= local <= 0.42:
                eye_style = "wink"
            angle = math.radians(-8.0)
            y -= 4.0
        elif move == "flip":
            flip_u = local / FLIP_DURATION
            if gain > 0.0:
                scale_x *= flip_scale(flip_u if level in {"rich", "pi3"} else min(1.0, flip_u * 1.15))
                flipping = True
            y = -math.sin(flip_u * math.pi) * 14.0 * gain
            angle = math.sin(flip_u * math.pi) * math.radians(12.0 * gain)
        elif move == "squint":
            eye_style = "happy"
            eye_open = min(eye_open, 0.55)
            y -= 5.0
            grow = 1.03
        elif move == "double_blink":
            angle = math.sin(t * 2.0) * math.radians(4.0)
        elif move == "sway":
            sway_u = local / 4.0
            x = math.sin(sway_u * math.tau) * (18.0 + (34.0 if level == "rich" else 28.0) * gain)
            y = math.sin(t * 2.4) * (6.0 + 6.0 * gain)
            angle = math.sin(sway_u * math.tau) * math.radians(10.0 + 8.0 * gain)

        if move not in {"look", "slide", "spin", "flip"}:
            angle += gaze_x * math.radians(4.0)

    hop, impulse_sx, impulse_sy = impulse_pose(impulse_age)
    y -= hop * (1.0 if gain > 0.0 else 0.35)
    scale_x += impulse_sx
    scale_y += impulse_sy
    if impulse_age < IMPULSE_DURATION:
        grow *= 1.0 + 0.04 * math.sin((impulse_age / IMPULSE_DURATION) * math.pi)

    if mood == "happy" and state not in {"error", "listening"}:
        bounce = abs(math.sin(t * 6.4)) * (3.0 + 7.0 * gain)
        y -= 3.0 + bounce
        eye_wide *= 1.04
        if state == "idle" and eye_style == "capsule":
            eye_style = "happy"
        if gain > 0.0 and happy_flip_age < HAPPY_FLIP_DURATION and state in {"idle", "speaking"}:
            flip_u = happy_flip_age / HAPPY_FLIP_DURATION
            scale_x *= flip_scale(flip_u)
            flipping = True
            y -= math.sin(flip_u * math.pi) * 16.0 * gain
            move = "happy_flip"

    if level == "off":
        x = 0.0
        y = math.sin(t * 2.2) * 2.0
        angle = 0.0
        grow = 1.0
        scale_x = 1.0 + 0.02 * breath
        scale_y = 1.0 - 0.02 * breath
        flipping = False

    sign_x = -1.0 if scale_x < 0.0 else 1.0
    sign_y = -1.0 if scale_y < 0.0 else 1.0
    abs_x = abs(scale_x)
    abs_y = abs(scale_y)
    if flipping and abs_x < 0.08:
        scale_x = sign_x * 0.08
        scale_y = sign_y * grow * max(0.72, abs_y)
    else:
        area = math.sqrt(max(0.2, abs_x * abs_y))
        scale_x = sign_x * grow * abs_x / area
        scale_y = sign_y * grow * abs_y / area
    if level != "off":
        x = _clamp(x, -64.0 if level == "rich" else -58.0, 64.0 if level == "rich" else 58.0)
        y = _clamp(y, -34.0, 22.0)
        scale_x = _clamp(scale_x, -1.32, 1.32)
        scale_y = _clamp(scale_y, -1.24, 1.24)
    return {
        "x": x,
        "y": y,
        "scale_x": scale_x,
        "scale_y": scale_y,
        "angle": angle,
        "gaze_x": gaze_x,
        "gaze_y": gaze_y,
        "eye_open": _clamp(eye_open, 0.08, 1.25),
        "eye_wide": eye_wide,
        "wink": wink,
        "eye_style": eye_style,
        "move": move,
    }


def _capsule_points(
    cx: float,
    cy: float,
    length: float,
    width: float,
    angle: float,
    segments: int = 8,
) -> list[tuple[float, float]]:
    radius = max(1.2, width * 0.5)
    half = max(radius, length * 0.5)
    spine = max(0.0, half - radius)
    points: list[tuple[float, float]] = []
    for i in range(segments + 1):
        theta = -math.pi / 2 + math.pi * i / segments
        points.append((spine + math.cos(theta) * radius, math.sin(theta) * radius))
    for i in range(segments + 1):
        theta = math.pi / 2 + math.pi * i / segments
        points.append((-spine + math.cos(theta) * radius, math.sin(theta) * radius))
    rotated: list[tuple[float, float]] = []
    for x, y in points:
        rx, ry = _rotate(x, y, angle)
        rotated.append((cx + rx, cy + ry))
    return rotated


def _fill_polygon(surface: pygame.Surface, color: tuple[int, ...], points: list[tuple[int, int]]) -> None:
    if len(points) < 3:
        return
    pygame.draw.polygon(surface, color, points)
    try:
        pygame.gfxdraw.aapolygon(surface, points, color[:3])
    except pygame.error:
        return


def _bake_glow(color: tuple[int, int, int], radius: int = GLOW_RADIUS) -> pygame.Surface:
    size = radius * 2 + 4
    glow = pygame.Surface((size, size), pygame.SRCALPHA)
    cx = cy = size // 2
    for step, ring in enumerate(range(radius, 70, -10)):
        alpha = 14 + step * 7
        pygame.draw.circle(glow, (*color, min(92, alpha)), (cx, cy), ring)
    return glow


class FaceAvatar:
    def __init__(self, animation_level: str = DEFAULT_ANIMATION_LEVEL) -> None:
        self.time = 0.0
        self.state = "idle"
        self.mood = "neutral"
        self.animation_level = resolve_animation_level(animation_level)
        self.impulse_age = 99.0
        self.happy_flip_age = 99.0
        self.last_dt = 1.0 / 30.0
        self._display_pose: dict[str, float | str] | None = None
        self._trail_pose: dict[str, float | str] | None = None
        self._glow_coral: pygame.Surface | None = None
        self._glow_pink: pygame.Surface | None = None
        self._glow_body: tuple[int, int, int] | None = None
        self._glow_highlight: tuple[int, int, int] | None = None
        self._fx: pygame.Surface | None = None

    def set_animation_level(self, animation_level: str) -> None:
        self.animation_level = resolve_animation_level(animation_level)

    def update(self, dt: float, state: str = "idle", amplitude: float = 0.0, mood: str = "neutral") -> None:
        del amplitude
        self.time += dt
        self.last_dt = max(0.001, dt)
        if state != self.state:
            self.state = state
            self.impulse_age = 0.0
        else:
            self.impulse_age += dt
        if mood != self.mood:
            if mood == "happy":
                self.happy_flip_age = 0.0
                self.impulse_age = 0.0
            self.mood = mood
        else:
            self.happy_flip_age += dt

    def _smooth_pose(self, target: dict[str, float | str]) -> dict[str, float | str]:
        if self._display_pose is None or self.animation_level == "off":
            self._display_pose = dict(target)
            return self._display_pose
        move = str(target.get("move") or "")
        tau = 0.045 if move in {"spin", "flip", "listen_spin", "happy_flip"} else 0.08
        alpha = 1.0 - math.exp(-self.last_dt / tau)
        previous = self._display_pose
        smoothed: dict[str, float | str] = dict(target)
        for key in ("x", "y", "scale_x", "scale_y", "gaze_x", "gaze_y", "eye_open", "eye_wide"):
            smoothed[key] = _lerp(float(previous[key]), float(target[key]), alpha)
        smoothed["angle"] = _lerp_angle(float(previous["angle"]), float(target["angle"]), alpha)
        self._display_pose = smoothed
        return smoothed

    def _glows(self) -> tuple[pygame.Surface, pygame.Surface]:
        if (
            self._glow_coral is None
            or self._glow_pink is None
            or self._glow_body != theme.FACE_BODY
            or self._glow_highlight != theme.FACE_HIGHLIGHT
        ):
            self._glow_coral = _bake_glow(theme.FACE_BODY)
            self._glow_pink = _bake_glow(theme.FACE_HIGHLIGHT)
            self._glow_body = theme.FACE_BODY
            self._glow_highlight = theme.FACE_HIGHLIGHT
        return self._glow_coral, self._glow_pink

    def draw(
        self,
        surface: pygame.Surface,
        *,
        state: str,
        mood: str,
        amplitude: float,
        t: float,
        envelope: list[float] | None = None,
    ) -> None:
        if state != self.state:
            self.state = state
            self.impulse_age = 0.0
        self.mood = mood
        pose = compute_pose(
            state,
            mood,
            amplitude,
            t,
            impulse_age=self.impulse_age,
            animation_level=self.animation_level,
            happy_flip_age=self.happy_flip_age,
        )
        pose = self._smooth_pose(pose)
        cx = AVATAR_CENTER[0] + float(pose["x"])
        cy = AVATAR_CENTER[1] + float(pose["y"])
        self._draw_backdrop(surface, cx, cy, state, mood, amplitude, t)
        if rich_fx_enabled(self.animation_level):
            self._draw_trail(surface)
        body = self._body_points(cx, cy, pose)
        _fill_polygon(surface, self._body_color(mood, state), body)
        self._draw_eyes(surface, cx, cy, pose, state, mood)
        if rich_fx_enabled(self.animation_level):
            self._draw_sparkles(surface, cx, cy, pose, t)
        if state == "thinking":
            self._draw_thinking_dots(surface, cx, cy, t)
            if rich_fx_enabled(self.animation_level):
                self._draw_think_orbit(surface, cx, cy, t)
        self._trail_pose = dict(pose)
        if state == "speaking":
            bar_y = cy + BODY_SIZE * float(pose["scale_y"]) + 18
            self._draw_voice_bars(surface, cx, bar_y, amplitude, envelope or [], t)
        if state == "error" or mood == "alert":
            self._draw_alert_ring(surface, cx, cy, t)

    def _map_point(
        self,
        lx: float,
        ly: float,
        cx: float,
        cy: float,
        pose: dict[str, float | str],
    ) -> tuple[int, int]:
        sx = lx * BODY_SIZE * float(pose["scale_x"])
        sy = ly * BODY_SIZE * float(pose["scale_y"])
        rx, ry = _rotate(sx, sy, float(pose["angle"]))
        return int(round(cx + rx)), int(round(cy + ry))

    def _body_points(self, cx: float, cy: float, pose: dict[str, float | str]) -> list[tuple[int, int]]:
        return [self._map_point(x, y, cx, cy, pose) for x, y in BODY_CONTOUR]

    def _body_color(self, mood: str, state: str) -> tuple[int, int, int]:
        if mood != "alert" and state != "error":
            return theme.FACE_BODY
        alert = theme.mood_color("alert")
        mix = ALERT_TINT
        mixed = tuple(
            int(theme.FACE_BODY[i] + (alert[i] - theme.FACE_BODY[i]) * mix) for i in range(3)
        )
        return mixed[0], mixed[1], mixed[2]

    def _draw_trail(self, surface: pygame.Surface) -> None:
        if self._trail_pose is None:
            return
        trail_cx = AVATAR_CENTER[0] + float(self._trail_pose["x"])
        trail_cy = AVATAR_CENTER[1] + float(self._trail_pose["y"])
        trail = self._body_points(trail_cx, trail_cy, self._trail_pose)
        fade_rgb = tuple(max(18, int(channel * 0.38)) for channel in theme.FACE_BODY)
        fade = (fade_rgb[0], fade_rgb[1], fade_rgb[2])
        _fill_polygon(surface, fade, trail)

    def _draw_sparkles(
        self,
        surface: pygame.Surface,
        cx: float,
        cy: float,
        pose: dict[str, float | str],
        t: float,
    ) -> None:
        move = str(pose.get("move") or "")
        if move not in {"spin", "flip", "listen_spin", "happy_flip", "slide"}:
            return
        for i in range(5):
            angle = t * 7.2 + i * (math.tau / 5.0)
            radius = 78 + 10 * math.sin(t * 5.0 + i)
            x = int(cx + math.cos(angle) * radius)
            y = int(cy + math.sin(angle) * radius * 0.72)
            pygame.draw.circle(surface, theme.FACE_HIGHLIGHT, (x, y), 3 if i % 2 == 0 else 2)

    def _draw_think_orbit(self, surface: pygame.Surface, cx: float, cy: float, t: float) -> None:
        for i in range(2):
            angle = t * 2.8 + i * math.pi
            x = int(cx + math.cos(angle) * 92)
            y = int(cy + math.sin(angle) * 54)
            pygame.draw.circle(surface, theme.FACE_HIGHLIGHT, (x, y), 4)

    def _draw_backdrop(
        self,
        surface: pygame.Surface,
        cx: float,
        cy: float,
        state: str,
        mood: str,
        amplitude: float,
        t: float,
    ) -> None:
        glow_coral, glow_pink = self._glows()
        glow = glow_pink if state == "listening" else glow_coral
        rect = glow.get_rect(center=(int(cx), int(cy)))
        surface.blit(glow, rect)

        amp = _clamp(amplitude, 0.0, 1.0)
        needs_fx = state in {"listening", "speaking"} or (mood == "happy" and state == "speaking")
        if not needs_fx:
            return
        if self._fx is None:
            self._fx = pygame.Surface((GLOW_RADIUS * 2 + 8, GLOW_RADIUS * 2 + 8), pygame.SRCALPHA)
        fx = self._fx
        fx.fill((0, 0, 0, 0))
        fx_cx = fx.get_width() // 2
        fx_cy = fx.get_height() // 2

        if state == "listening":
            speed = 1.55 + 0.85 * amp
            for i in range(3):
                phase = (t * speed + i * 0.33) % 1.0
                radius = int(78 + phase * (92 + 28 * amp))
                alpha = int((170 + 50 * amp) * (1.0 - phase))
                pygame.draw.circle(fx, (*theme.FACE_HIGHLIGHT, alpha), (fx_cx, fx_cy), radius, 3)

        if state == "speaking":
            pulse = 112 + 22 * amp + 6 * math.sin(t * 14.0)
            pygame.draw.circle(fx, theme.FACE_BODY_A100, (fx_cx, fx_cy), int(pulse), 3)

        if mood == "happy" and state == "speaking":
            pygame.draw.circle(fx, theme.FACE_HIGHLIGHT_A36, (fx_cx, fx_cy), 138)

        surface.blit(fx, fx.get_rect(center=(int(cx), int(cy))))

    def _draw_eyes(
        self,
        surface: pygame.Surface,
        cx: float,
        cy: float,
        pose: dict[str, float | str],
        state: str,
        mood: str,
    ) -> None:
        style = str(pose["eye_style"])
        happy = style == "happy" or (mood == "happy" and state == "speaking" and style != "wide")
        worried = state == "error" or mood == "alert" or style == "squint"
        wink = float(pose["wink"])
        if abs(float(pose["scale_x"])) < 0.16:
            return
        for eye, inward, side in ((LEFT_EYE, 1.0, -1.0), (RIGHT_EYE, -1.0, 1.0)):
            local_x = eye["x"] + float(pose["gaze_x"]) * 0.08
            local_y = eye["y"] + float(pose["gaze_y"]) * 0.07
            length = eye["length"] * float(pose["eye_wide"])
            eye_open = float(pose["eye_open"])
            if style == "wink" and ((wink < 0 and side < 0) or (wink > 0 and side > 0)):
                eye_open = 0.08
            width = eye["width"] * float(pose["eye_wide"]) * eye_open
            angle = eye["angle"] + float(pose["angle"])
            if worried:
                angle += inward * 0.18
                width *= 0.78
            if (happy or style == "happy") and eye_open > 0.4 and style != "wink":
                self._draw_happy_eye(surface, cx, cy, pose, local_x, local_y, length)
                continue
            mapped_cx, mapped_cy = self._map_point(local_x, local_y, cx, cy, pose)
            scale_avg = (abs(float(pose["scale_x"])) + abs(float(pose["scale_y"]))) * 0.5
            if abs(float(pose["scale_x"])) < 0.16:
                continue
            pixel_length = length * BODY_SIZE * scale_avg
            pixel_width = max(2.2, width * BODY_SIZE * scale_avg)
            points = _capsule_points(mapped_cx, mapped_cy, pixel_length, pixel_width, angle, segments=8)
            _fill_polygon(surface, EYE_COLOR, [(int(round(x)), int(round(y))) for x, y in points])

    def _draw_happy_eye(
        self,
        surface: pygame.Surface,
        cx: float,
        cy: float,
        pose: dict[str, float | str],
        local_x: float,
        local_y: float,
        length: float,
    ) -> None:
        points: list[tuple[int, int]] = []
        half = length * 0.50
        for i in range(11):
            u = i / 10
            lx = local_x + _lerp(-half, half, u)
            arch = math.sin(u * math.pi) * 0.09
            ly = local_y + 0.015 - arch
            points.append(self._map_point(lx, ly, cx, cy, pose))
        if len(points) >= 2:
            pygame.draw.lines(surface, EYE_COLOR, False, points, 6)
            pygame.draw.circle(surface, EYE_COLOR, points[0], 3)
            pygame.draw.circle(surface, EYE_COLOR, points[-1], 3)

    def _draw_thinking_dots(self, surface: pygame.Surface, cx: float, cy: float, t: float) -> None:
        origin_y = cy - BODY_SIZE * 1.22
        for i in range(3):
            angle = t * 3.6 + i * (2 * math.pi / 3)
            depth = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(angle))
            x = int(cx + 10 + math.cos(angle) * 30)
            y = int(origin_y + math.sin(angle) * 12)
            radius = int(4 + 4 * depth)
            color = theme.FACE_DOT if i == 1 else theme.FACE_BODY
            pygame.draw.circle(surface, (*theme.FACE_BODY, int(50 + 50 * depth)), (x, y), radius + 3)
            pygame.draw.circle(surface, color, (x, y), radius)

    def _draw_voice_bars(
        self,
        surface: pygame.Surface,
        cx: float,
        cy: float,
        amplitude: float,
        envelope: list[float],
        t: float,
    ) -> None:
        samples = envelope or [amplitude]
        count = 11
        spacing = 12
        start_x = cx - (count - 1) * spacing / 2
        env_len = max(1, len(samples) - 1)
        playhead = int(t * 30.0) % max(1, len(samples))
        for i in range(count):
            env_sample = samples[(playhead + i) % len(samples)]
            sample = _clamp(0.35 * env_sample + 0.65 * amplitude, 0.0, 1.0)
            wobble = 0.62 + 0.38 * math.sin(t * 16.0 + i * 0.85)
            height = 6 + (0.2 + sample) * 26 * wobble + amplitude * 14
            x = int(start_x + i * spacing)
            color = theme.FACE_BODY if i % 2 == 0 else theme.FACE_HIGHLIGHT
            pygame.draw.line(surface, color, (x, int(cy - height / 2)), (x, int(cy + height / 2)), 3)
            pygame.draw.circle(surface, color, (x, int(cy - height / 2)), 2)
            pygame.draw.circle(surface, color, (x, int(cy + height / 2)), 2)

    def _draw_alert_ring(self, surface: pygame.Surface, cx: float, cy: float, t: float) -> None:
        pulse = 0.5 + 0.5 * math.sin(t * 12.0)
        radius = int(128 + pulse * 14)
        color = theme.mood_color("alert")
        pygame.draw.circle(surface, (*color, 120), (int(cx), int(cy)), radius, 3)
