"""Animated Tony avatar matching the coral chat-icon silhouette."""

from __future__ import annotations

import math

import pygame
import pygame.gfxdraw

from tony_companion.ui.layout import AVATAR_CENTER
from tony_companion.ui.theme import CORAL, CORAL_PINK, EYE_BLACK

# Normalised contour traced from Tony's 512×512 chat icon (centroid origin).
BODY_CONTOUR: tuple[tuple[float, float], ...] = (
    (-0.37604, -1.07024),
    (-0.30929, -1.06599),
    (-0.24431, -1.05748),
    (-0.18285, -1.04045),
    (-0.12369, -1.01789),
    (-0.06652, -0.99051),
    (-0.01060, -0.96013),
    (0.04407, -0.92673),
    (0.09875, -0.89333),
    (0.15217, -0.85692),
    (0.20560, -0.82052),
    (0.26028, -0.78712),
    (0.31370, -0.75071),
    (0.36713, -0.71431),
    (0.42181, -0.68091),
    (0.47523, -0.64450),
    (0.52973, -0.61067),
    (0.58333, -0.57470),
    (0.63676, -0.53829),
    (0.69118, -0.50428),
    (0.74486, -0.46849),
    (0.79829, -0.43208),
    (0.85172, -0.39568),
    (0.90515, -0.35927),
    (0.95733, -0.31986),
    (1.00694, -0.27439),
    (1.04944, -0.22349),
    (1.08585, -0.17006),
    (1.11333, -0.11293),
    (1.13035, -0.05148),
    (1.13035, 0.01703),
    (1.11648, 0.07979),
    (1.09205, 0.13818),
    (1.05871, 0.19288),
    (1.01971, 0.24523),
    (0.97687, 0.29600),
    (0.92843, 0.34444),
    (0.87750, 0.38686),
    (0.82656, 0.42929),
    (0.77438, 0.46870),
    (0.72095, 0.50511),
    (0.66752, 0.54152),
    (0.61285, 0.57491),
    (0.55737, 0.60635),
    (0.50120, 0.63614),
    (0.44509, 0.66608),
    (0.38886, 0.69572),
    (0.33093, 0.72125),
    (0.27359, 0.74822),
    (0.21518, 0.77259),
    (0.15676, 0.79696),
    (0.09743, 0.81912),
    (0.03774, 0.84040),
    (-0.02346, 0.85804),
    (-0.08437, 0.87639),
    (-0.14652, 0.89173),
    (-0.20867, 0.90708),
    (-0.27307, 0.91699),
    (-0.33805, 0.92550),
    (-0.40480, 0.92976),
    (-0.47224, 0.92718),
    (-0.53813, 0.92086),
    (-0.59975, 0.90423),
    (-0.65745, 0.87814),
    (-0.70963, 0.83872),
    (-0.75205, 0.78778),
    (-0.78029, 0.73097),
    (-0.80079, 0.67096),
    (-0.81313, 0.60756),
    (-0.81859, 0.54131),
    (-0.81859, 0.47281),
    (-0.81433, 0.40606),
    (-0.80781, 0.34026),
    (-0.80157, 0.27433),
    (-0.79306, 0.20935),
    (-0.78880, 0.14261),
    (-0.78029, 0.07762),
    (-0.77322, 0.01205),
    (-0.76753, -0.05410),
    (-0.75901, -0.11909),
    (-0.75476, -0.18583),
    (-0.74625, -0.25081),
    (-0.73862, -0.31616),
    (-0.73348, -0.38254),
    (-0.72497, -0.44752),
    (-0.72072, -0.51427),
    (-0.71221, -0.57925),
    (-0.70102, -0.64313),
    (-0.68869, -0.70652),
    (-0.67335, -0.76868),
    (-0.65198, -0.82834),
    (-0.62710, -0.88654),
    (-0.59306, -0.94094),
    (-0.54878, -0.99111),
    (-0.49660, -1.03053),
    (-0.43926, -1.05748),
)

# Near/left eye is chunkier than the far/right eye, matching the icon perspective.
LEFT_EYE = {"x": 0.10062, "y": -0.39624, "length": 0.45986, "width": 0.20356, "angle": math.radians(36.51)}
RIGHT_EYE = {"x": 0.49747, "y": -0.49896, "length": 0.45578, "width": 0.11883, "angle": math.radians(39.03)}

BODY_SIZE = 118.0
BLINK_PERIOD = 4.1
LOOK_PERIOD = 9.0
SUPERSAMPLE = 2
BUFFER_ORIGIN = (176, 2)
BUFFER_SIZE = (448, 404)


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


def blink_amount(t: float) -> float:
    """Return 0 when eyes are open and 1 when fully shut."""
    phase = t % BLINK_PERIOD
    close_at = BLINK_PERIOD - 0.18
    if phase < close_at:
        return 0.0
    u = (phase - close_at) / 0.18
    if u < 0.45:
        return _smoothstep(0.0, 0.45, u)
    return 1.0 - _smoothstep(0.45, 1.0, u)


def idle_look(t: float) -> tuple[float, float]:
    """Curious idle gaze: left, centre, right, up, centre."""
    phase = t % LOOK_PERIOD
    keys = (
        (0.0, 0.0, 0.0),
        (1.1, -1.0, 0.05),
        (2.4, -1.0, 0.05),
        (3.3, 0.0, 0.0),
        (4.6, 1.0, -0.04),
        (5.8, 1.0, -0.04),
        (6.7, 0.15, -0.85),
        (7.8, 0.15, -0.85),
        (8.6, 0.0, 0.0),
        (LOOK_PERIOD, 0.0, 0.0),
    )
    for index in range(len(keys) - 1):
        t0, x0, y0 = keys[index]
        t1, x1, y1 = keys[index + 1]
        if t0 <= phase <= t1:
            u = _smoothstep(t0, t1, phase)
            return _lerp(x0, x1, u), _lerp(y0, y1, u)
    return 0.0, 0.0


def _capsule_points(
    cx: float,
    cy: float,
    length: float,
    width: float,
    angle: float,
    segments: int = 10,
) -> list[tuple[float, float]]:
    radius = max(1.2, width * 0.5)
    half = max(radius, length * 0.5)
    spine = max(0.0, half - radius)
    points: list[tuple[float, float]] = []
    segments = max(segments, 12)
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


class FaceAvatar:
    def __init__(self) -> None:
        self.time = 0.0
        self._hi: pygame.Surface | None = None
        self._lo: pygame.Surface | None = None

    def update(self, dt: float) -> None:
        self.time += dt

    def _buffers(self) -> tuple[pygame.Surface, pygame.Surface]:
        if self._hi is None or self._lo is None:
            hi_size = (BUFFER_SIZE[0] * SUPERSAMPLE, BUFFER_SIZE[1] * SUPERSAMPLE)
            self._hi = pygame.Surface(hi_size, pygame.SRCALPHA)
            self._lo = pygame.Surface(BUFFER_SIZE, pygame.SRCALPHA)
        return self._hi, self._lo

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
        pose = self._pose(state, mood, amplitude, t)
        hi, lo = self._buffers()
        hi.fill((0, 0, 0, 0))
        ss = float(SUPERSAMPLE)
        cx = (AVATAR_CENTER[0] + pose["x"] - BUFFER_ORIGIN[0]) * ss
        cy = (AVATAR_CENTER[1] + pose["y"] - BUFFER_ORIGIN[1]) * ss
        self._draw_backdrop(hi, cx, cy, state, mood, amplitude, t, ss)
        body = self._body_points(cx, cy, pose, ss)
        _fill_polygon(hi, CORAL, body)
        self._draw_eyes(hi, cx, cy, pose, state, mood, ss)
        if state == "thinking":
            self._draw_thinking_dots(hi, cx, cy, t, ss)
        if state == "speaking":
            bar_y = cy + BODY_SIZE * pose["scale_y"] * ss + 18 * ss
            self._draw_voice_bars(hi, cx, bar_y, amplitude, envelope or [], t, ss)
        if state == "error" or mood == "alert":
            self._draw_alert_ring(hi, cx, cy, t, ss)
        pygame.transform.smoothscale(hi, BUFFER_SIZE, lo)
        surface.blit(lo, BUFFER_ORIGIN)

    def _pose(self, state: str, mood: str, amplitude: float, t: float) -> dict[str, float]:
        amp = _clamp(amplitude, 0.0, 1.0)
        breath = math.sin(t * 1.55)
        scale_x = 1.0 + 0.028 * breath
        scale_y = 1.0 - 0.028 * breath
        x = 0.0
        y = math.sin(t * 1.35) * 6.0
        angle = math.sin(t * 0.55) * 0.025
        gaze_x, gaze_y = idle_look(t)
        eye_open = 1.0 - blink_amount(t)
        eye_wide = 1.0
        grow = 1.0

        if state == "listening":
            y = -10.0 + math.sin(t * 7.2) * 2.4
            grow = 1.06
            angle = math.sin(t * 7.2) * 0.03
            gaze_x, gaze_y = 0.0, -0.12
            eye_wide = 1.14
            eye_open = max(eye_open, 0.92)
        elif state == "thinking":
            x = math.sin(t * 1.15) * 7.0
            y = math.sin(t * 2.3) * 5.0
            angle = math.sin(t * 1.15) * 0.11
            gaze_x = 0.55 * math.sin(t * 0.9)
            gaze_y = -0.7
            eye_open *= 0.86
        elif state == "speaking":
            bounce = 0.55 + 0.45 * amp
            y = math.sin(t * 9.0) * (3.0 + 7.0 * amp) - 4.0 * amp
            squash = 0.08 * amp * math.sin(t * 11.0)
            scale_x += squash
            scale_y -= squash
            grow = 1.0 + 0.05 * bounce
            angle = math.sin(t * 8.0) * (0.03 + 0.05 * amp)
            gaze_x, gaze_y = 0.0, 0.04 * amp
            eye_wide = 1.04
        elif state == "error" or mood == "alert":
            x = math.sin(t * 22.0) * 7.0
            y = 2.0
            angle = math.sin(t * 22.0) * 0.05
            gaze_x, gaze_y = 0.0, 0.18
            eye_open *= 0.62
            eye_wide = 0.9
        else:
            angle += gaze_x * 0.07
            x += gaze_x * 3.0

        if mood == "happy" and state != "error":
            y -= 2.0
            eye_wide *= 1.03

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
            "eye_open": _clamp(eye_open, 0.08, 1.2),
            "eye_wide": eye_wide,
        }

    def _map_point(
        self,
        lx: float,
        ly: float,
        cx: float,
        cy: float,
        pose: dict[str, float],
        ss: float,
    ) -> tuple[int, int]:
        sx = lx * BODY_SIZE * pose["scale_x"] * ss
        sy = ly * BODY_SIZE * pose["scale_y"] * ss
        rx, ry = _rotate(sx, sy, pose["angle"])
        return int(round(cx + rx)), int(round(cy + ry))

    def _body_points(self, cx: float, cy: float, pose: dict[str, float], ss: float) -> list[tuple[int, int]]:
        return [self._map_point(x, y, cx, cy, pose, ss) for x, y in BODY_CONTOUR]

    def _draw_backdrop(
        self,
        surface: pygame.Surface,
        cx: float,
        cy: float,
        state: str,
        mood: str,
        amplitude: float,
        t: float,
        ss: float,
    ) -> None:
        glow_color = CORAL_PINK if state == "listening" else CORAL
        amp = _clamp(amplitude, 0.0, 1.0)
        base = 132 + 8 * math.sin(t * 1.4)
        if state == "speaking":
            base = 138 + 22 * amp
        for step, radius in enumerate(range(int(base), 86, -8)):
            alpha = 16 + step * 5
            pygame.draw.circle(
                surface,
                (*glow_color, min(88, alpha)),
                (int(cx), int(cy)),
                int(radius * ss),
            )

        if state == "listening":
            for i in range(3):
                phase = (t * 0.85 + i * 0.33) % 1.0
                radius = int((86 + phase * 88) * ss)
                alpha = int(150 * (1.0 - phase))
                pygame.draw.circle(surface, (*CORAL_PINK, alpha), (int(cx), int(cy)), radius, max(2, int(3 * ss)))

        if state == "speaking":
            pulse = (118 + 16 * amp + 5 * math.sin(t * 10.0)) * ss
            pygame.draw.circle(surface, (*CORAL, 90), (int(cx), int(cy)), int(pulse), max(2, int(3 * ss)))

        if mood == "happy" and state == "speaking":
            pygame.draw.circle(surface, (*CORAL_PINK, 40), (int(cx), int(cy)), int(136 * ss))

    def _draw_eyes(
        self,
        surface: pygame.Surface,
        cx: float,
        cy: float,
        pose: dict[str, float],
        state: str,
        mood: str,
        ss: float,
    ) -> None:
        happy = mood == "happy" and state == "speaking"
        worried = state == "error" or mood == "alert"
        for eye, inward in ((LEFT_EYE, 1.0), (RIGHT_EYE, -1.0)):
            local_x = eye["x"] + pose["gaze_x"] * 0.07
            local_y = eye["y"] + pose["gaze_y"] * 0.06
            length = eye["length"] * pose["eye_wide"]
            width = eye["width"] * pose["eye_wide"] * pose["eye_open"]
            angle = eye["angle"] + pose["angle"]
            if worried:
                angle += inward * 0.18
                width *= 0.78
            if happy and pose["eye_open"] > 0.45:
                self._draw_happy_eye(surface, cx, cy, pose, local_x, local_y, length, ss)
                continue
            mapped_cx, mapped_cy = self._map_point(local_x, local_y, cx, cy, pose, ss)
            pixel_length = length * BODY_SIZE * (pose["scale_x"] + pose["scale_y"]) * 0.5 * ss
            pixel_width = max(2.4 * ss, width * BODY_SIZE * (pose["scale_x"] + pose["scale_y"]) * 0.5 * ss)
            points = _capsule_points(mapped_cx, mapped_cy, pixel_length, pixel_width, angle, segments=14)
            _fill_polygon(surface, EYE_BLACK, [(int(round(x)), int(round(y))) for x, y in points])

    def _draw_happy_eye(
        self,
        surface: pygame.Surface,
        cx: float,
        cy: float,
        pose: dict[str, float],
        local_x: float,
        local_y: float,
        length: float,
        ss: float,
    ) -> None:
        points: list[tuple[int, int]] = []
        half = length * 0.50
        for i in range(13):
            u = i / 12
            lx = local_x + _lerp(-half, half, u)
            arch = math.sin(u * math.pi) * 0.09
            ly = local_y + 0.015 - arch
            points.append(self._map_point(lx, ly, cx, cy, pose, ss))
        if len(points) >= 2:
            width = max(4, int(8 * ss))
            pygame.draw.lines(surface, EYE_BLACK, False, points, width)
            pygame.draw.circle(surface, EYE_BLACK, points[0], max(2, int(3 * ss)))
            pygame.draw.circle(surface, EYE_BLACK, points[-1], max(2, int(3 * ss)))

    def _draw_thinking_dots(self, surface: pygame.Surface, cx: float, cy: float, t: float, ss: float) -> None:
        origin_y = cy - BODY_SIZE * 1.18 * ss
        for i in range(3):
            angle = t * 2.1 + i * (2 * math.pi / 3)
            x = int(cx + 8 * ss + math.cos(angle) * 26 * ss)
            y = int(origin_y + math.sin(angle) * 9 * ss)
            color = (255, 236, 240) if i == 1 else CORAL
            pygame.draw.circle(surface, (*CORAL, 80), (x, y), int(8 * ss))
            pygame.draw.circle(surface, color, (x, y), int(5 * ss))

    def _draw_voice_bars(
        self,
        surface: pygame.Surface,
        cx: float,
        cy: float,
        amplitude: float,
        envelope: list[float],
        t: float,
        ss: float,
    ) -> None:
        samples = envelope or [amplitude]
        count = 9
        spacing = 13 * ss
        start_x = cx - (count - 1) * spacing / 2
        for i in range(count):
            sample = samples[int((i / count) * max(1, len(samples) - 1))]
            wobble = 0.55 + 0.45 * math.sin(t * 10.0 + i * 0.7)
            height = (5 + (0.25 + sample) * 18 * wobble + amplitude * 10) * ss
            x = int(start_x + i * spacing)
            color = CORAL if i % 2 == 0 else CORAL_PINK
            pygame.draw.line(
                surface,
                color,
                (x, int(cy - height / 2)),
                (x, int(cy + height / 2)),
                max(2, int(3 * ss)),
            )
            pygame.draw.circle(surface, color, (x, int(cy - height / 2)), max(2, int(2.4 * ss)))
            pygame.draw.circle(surface, color, (x, int(cy + height / 2)), max(2, int(2.4 * ss)))

    def _draw_alert_ring(self, surface: pygame.Surface, cx: float, cy: float, t: float, ss: float) -> None:
        pulse = 0.5 + 0.5 * math.sin(t * 8.0)
        radius = int((132 + pulse * 10) * ss)
        color = (255, 168, 72) if pulse > 0.5 else (255, 92, 92)
        pygame.draw.circle(surface, (*color, 180), (int(cx), int(cy)), radius, max(2, int(4 * ss)))
