"""Animated Tony avatar matching the coral chat-icon silhouette."""

from __future__ import annotations

import math

import pygame
import pygame.gfxdraw

from tony_companion.ui import theme
from tony_companion.ui.layout import AVATAR_CENTER
from tony_companion.ui.theme import EYE_BLACK

# 48-point contour traced from Tony's chat icon (centroid origin).
BODY_CONTOUR: tuple[tuple[float, float], ...] = (
    (-0.37604, -1.07024),
    (-0.24431, -1.05748),
    (-0.12369, -1.01789),
    (-0.01060, -0.96013),
    (0.09875, -0.89333),
    (0.20560, -0.82052),
    (0.31370, -0.75071),
    (0.42181, -0.68091),
    (0.52973, -0.61067),
    (0.63676, -0.53829),
    (0.74486, -0.46849),
    (0.85172, -0.39568),
    (0.95733, -0.31986),
    (1.04944, -0.22349),
    (1.11333, -0.11293),
    (1.13035, 0.01703),
    (1.09205, 0.13818),
    (1.01971, 0.24523),
    (0.92843, 0.34444),
    (0.82656, 0.42929),
    (0.72095, 0.50511),
    (0.61285, 0.57491),
    (0.50120, 0.63614),
    (0.38886, 0.69572),
    (0.27359, 0.74822),
    (0.15676, 0.79696),
    (0.03774, 0.84040),
    (-0.08437, 0.87639),
    (-0.20867, 0.90708),
    (-0.33805, 0.92550),
    (-0.47224, 0.92718),
    (-0.59975, 0.90423),
    (-0.70963, 0.83872),
    (-0.78029, 0.73097),
    (-0.81313, 0.60756),
    (-0.81859, 0.47281),
    (-0.80781, 0.34026),
    (-0.79306, 0.20935),
    (-0.78029, 0.07762),
    (-0.76753, -0.05410),
    (-0.75476, -0.18583),
    (-0.73862, -0.31616),
    (-0.72497, -0.44752),
    (-0.71221, -0.57925),
    (-0.68869, -0.70652),
    (-0.65198, -0.82834),
    (-0.59306, -0.94094),
    (-0.49660, -1.03053),
)

LEFT_EYE = {"x": 0.10062, "y": -0.39624, "length": 0.45986, "width": 0.20356, "angle": math.radians(36.51)}
RIGHT_EYE = {"x": 0.49747, "y": -0.49896, "length": 0.45578, "width": 0.11883, "angle": math.radians(39.03)}

BODY_SIZE = 118.0
IDLE_CYCLE = 15.2
IDLE_MOVES: tuple[tuple[str, float, float], ...] = (
    ("breathe", 0.0, 2.5),
    ("hop", 2.5, 5.0),
    ("look", 5.0, 7.6),
    ("wink", 7.6, 9.8),
    ("double_blink", 9.8, 12.2),
    ("squint", 12.2, 15.2),
)
IMPULSE_DURATION = 0.34
GLOW_RADIUS = 148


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
) -> dict[str, float | str]:
    """Time-based Tony pose used by the renderer and unit tests."""
    amp = _clamp(amplitude, 0.0, 1.0)
    breath = math.sin(t * 3.15)
    scale_x = 1.0 + 0.045 * breath
    scale_y = 1.0 - 0.045 * breath
    x = math.sin(t * 1.85) * 4.0
    y = math.sin(t * 2.55) * 8.0
    angle = math.sin(t * 1.35) * math.radians(6.0)
    gaze_x, gaze_y = idle_look(t)
    eye_open = 1.0 - blink_amount(t)
    eye_wide = 1.0
    grow = 1.0
    wink = 0.0  # 0 none, <0 left, >0 right
    eye_style = "capsule"
    move = "state"

    if state == "listening":
        hop = abs(math.sin(t * 9.4)) * 7.0
        y = -16.0 - hop + math.sin(t * 11.0) * 2.0
        grow = 1.08
        angle = math.radians(-12.0) + math.sin(t * 8.6) * math.radians(4.0)
        gaze_x = math.sin(t * 5.4) * 0.22
        gaze_y = -0.28 + math.sin(t * 6.2) * 0.08
        eye_wide = 1.22
        eye_open = max(eye_open, 0.94)
        squash = 0.07 * amp * math.sin(t * 14.0)
        scale_x += squash
        scale_y -= squash
        x += 6.0
        move = "listen"
    elif state == "thinking":
        sway = math.sin(t * 2.55)
        x = sway * 12.0
        y = math.sin(t * 4.4) * 7.0
        angle = sway * math.radians(23.0)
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
        y = math.sin(t * 13.5) * (5.0 + 12.0 * amp) - 8.0 * amp
        squash = 0.13 * amp * math.sin(t * 15.0)
        scale_x += squash
        scale_y -= squash
        grow = 1.0 + 0.07 * bounce
        angle = math.sin(t * 11.2) * math.radians(14.0 + 6.0 * amp)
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
        x = math.sin(t * 28.0) * 11.0
        y = 4.0 + math.sin(t * 31.0) * 3.0
        angle = math.sin(t * 26.0) * math.radians(24.0)
        gaze_x, gaze_y = 0.0, 0.22
        eye_open *= 0.48
        eye_wide = 0.86
        eye_style = "squint"
        move = "error"
    else:
        move, local = idle_move_at(t)
        if move == "breathe":
            y = math.sin(t * 2.7) * 9.0
            angle = math.sin(t * 1.5) * math.radians(5.5)
        elif move == "hop":
            hop_u = _clamp(local / 0.42, 0.0, 1.0)
            hop = math.sin(hop_u * math.pi) * 28.0 if local < 0.42 else 0.0
            y = -hop + math.sin(t * 2.7) * 4.0
            squash = math.sin(hop_u * math.pi) * 0.14 if local < 0.42 else 0.0
            scale_x += squash
            scale_y -= squash * 1.15
            if 0.42 <= local < 0.62:
                land = (local - 0.42) / 0.20
                scale_x += 0.10 * (1.0 - land)
                scale_y -= 0.12 * (1.0 - land)
        elif move == "look":
            angle = gaze_x * math.radians(20.0) + gaze_y * math.radians(-8.0)
            x += gaze_x * 10.0
            y += gaze_y * 6.0
        elif move == "wink":
            wink = 1.0
            if 0.18 <= local <= 0.42:
                eye_style = "wink"
            angle = math.radians(-8.0)
            y -= 4.0
        elif move == "squint":
            eye_style = "happy"
            eye_open = min(eye_open, 0.55)
            y -= 5.0
            grow = 1.03
        elif move == "double_blink":
            angle = math.sin(t * 2.0) * math.radians(4.0)

        if move != "look":
            angle += gaze_x * math.radians(4.0)

    hop, impulse_sx, impulse_sy = impulse_pose(impulse_age)
    y -= hop
    scale_x += impulse_sx
    scale_y += impulse_sy
    if impulse_age < IMPULSE_DURATION:
        grow *= 1.0 + 0.04 * math.sin((impulse_age / IMPULSE_DURATION) * math.pi)

    if mood == "happy" and state not in {"error", "listening"}:
        y -= 3.0
        eye_wide *= 1.04
        if state == "idle" and eye_style == "capsule":
            eye_style = "happy"

    area = math.sqrt(max(0.2, scale_x * scale_y))
    scale_x = grow * scale_x / area
    scale_y = grow * scale_y / area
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
    def __init__(self) -> None:
        self.time = 0.0
        self.state = "idle"
        self.impulse_age = 99.0
        self._glow_coral: pygame.Surface | None = None
        self._glow_pink: pygame.Surface | None = None
        self._glow_body: tuple[int, int, int] | None = None
        self._glow_highlight: tuple[int, int, int] | None = None
        self._fx: pygame.Surface | None = None

    def update(self, dt: float, state: str = "idle", amplitude: float = 0.0) -> None:
        del amplitude
        self.time += dt
        if state != self.state:
            self.state = state
            self.impulse_age = 0.0
        else:
            self.impulse_age += dt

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
        pose = compute_pose(state, mood, amplitude, t, impulse_age=self.impulse_age)
        cx = AVATAR_CENTER[0] + float(pose["x"])
        cy = AVATAR_CENTER[1] + float(pose["y"])
        self._draw_backdrop(surface, cx, cy, state, mood, amplitude, t)
        body = self._body_points(cx, cy, pose)
        _fill_polygon(surface, theme.FACE_BODY, body)
        self._draw_eyes(surface, cx, cy, pose, state, mood)
        if state == "thinking":
            self._draw_thinking_dots(surface, cx, cy, t)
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
            pixel_length = length * BODY_SIZE * (float(pose["scale_x"]) + float(pose["scale_y"])) * 0.5
            pixel_width = max(2.2, width * BODY_SIZE * (float(pose["scale_x"]) + float(pose["scale_y"])) * 0.5)
            points = _capsule_points(mapped_cx, mapped_cy, pixel_length, pixel_width, angle, segments=8)
            _fill_polygon(surface, EYE_BLACK, [(int(round(x)), int(round(y))) for x, y in points])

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
            pygame.draw.lines(surface, EYE_BLACK, False, points, 6)
            pygame.draw.circle(surface, EYE_BLACK, points[0], 3)
            pygame.draw.circle(surface, EYE_BLACK, points[-1], 3)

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
        color = (255, 168, 72) if pulse > 0.5 else (255, 92, 92)
        pygame.draw.circle(surface, (*color, 190), (int(cx), int(cy)), radius, 4)
