"""Canonical Jarvis desk-avatar definition.

Renderers and config must read shape, colour, motion, and default identity
from this module. Do not hard-code Jarvis body, eye, glow, trail, or spark
colours in face.py, orb.py, scene.py, or hud.py.
"""

from __future__ import annotations

import math

NAME = "Jarvis"
DEFAULT_THEME = "purple"
DEFAULT_ANIMATION_LEVEL = "rich"
BODY_HEX = "#A97FFF"
BODY_COLOR: tuple[int, int, int] = (169, 127, 255)
HIGHLIGHT_COLOR: tuple[int, int, int] = (214, 190, 255)
DOT_COLOR: tuple[int, int, int] = (245, 236, 255)
GLOW_COLOR: tuple[int, int, int] = BODY_COLOR
TRAIL_COLOR: tuple[int, int, int] = (64, 48, 97)
SPARK_COLOR: tuple[int, int, int] = HIGHLIGHT_COLOR
EYE_COLOR: tuple[int, int, int] = (6, 6, 8)
EYE_STYLE = "capsule"
PILL_ACTIVE: tuple[int, int, int] = (88, 48, 140)
ALERT_COLOR: tuple[int, int, int] = (251, 113, 133)
ALERT_TINT = 0.16
HAPPY_COLOR: tuple[int, int, int] = HIGHLIGHT_COLOR
THINKING_COLOR: tuple[int, int, int] = (251, 191, 36)
LISTENING_COLOR: tuple[int, int, int] = (96, 165, 250)
SPEAKING_COLOR: tuple[int, int, int] = (232, 121, 249)

# 48-point rounded teardrop / blob traced from the Jarvis reference silhouette.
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

LEFT_EYE = {
    "x": 0.10062,
    "y": -0.39624,
    "length": 0.45986,
    "width": 0.20356,
    "angle": math.radians(36.51),
}
RIGHT_EYE = {
    "x": 0.49747,
    "y": -0.49896,
    "length": 0.45578,
    "width": 0.11883,
    "angle": math.radians(39.03),
}

BODY_SIZE = 118.0
GLOW_RADIUS = 148
IDLE_CYCLE = 24.0
IDLE_MOVES: tuple[tuple[str, float, float], ...] = (
    ("breathe", 0.0, 2.4),
    ("hop", 2.4, 4.8),
    ("slide", 4.8, 7.6),
    ("look", 7.6, 10.2),
    ("spin", 10.2, 11.6),
    ("wink", 11.6, 13.6),
    ("flip", 13.6, 15.0),
    ("double_blink", 15.0, 17.4),
    ("squint", 17.4, 20.0),
    ("sway", 20.0, 24.0),
)
IMPULSE_DURATION = 0.34
WAKE_SPIN_DURATION = 0.72
HAPPY_FLIP_DURATION = 0.78
SLIDE_DURATION = 2.8
SPIN_DURATION = 1.4
FLIP_DURATION = 1.4
ORBIT_SPEED = 2.4
SPEECH_PULSE_HZ = 14.0

MOTIONS: dict[str, dict[str, float | str]] = {
    "slide": {"start": 4.8, "end": 7.6, "duration": SLIDE_DURATION},
    "spin": {"start": 10.2, "end": 11.6, "duration": SPIN_DURATION},
    "flip": {"start": 13.6, "end": 15.0, "duration": FLIP_DURATION},
    "orbit": {"state": "thinking", "speed": ORBIT_SPEED},
    "speech_pulse": {"state": "speaking", "hz": SPEECH_PULSE_HZ},
    "happy_flip": {"duration": HAPPY_FLIP_DURATION},
    "wake_spin": {"duration": WAKE_SPIN_DURATION},
}

PURPLE_MOODS: dict[str, tuple[int, int, int]] = {
    "neutral": BODY_COLOR,
    "happy": HAPPY_COLOR,
    "thinking": THINKING_COLOR,
    "alert": ALERT_COLOR,
}
PURPLE_STATES: dict[str, tuple[int, int, int]] = {
    "idle": BODY_COLOR,
    "listening": LISTENING_COLOR,
    "thinking": THINKING_COLOR,
    "speaking": SPEAKING_COLOR,
    "error": ALERT_COLOR,
}
