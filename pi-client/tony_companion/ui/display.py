"""HyperPixel / KMSDRM rotation helpers and inverse touch mapping."""

from __future__ import annotations

LOGICAL_WIDTH = 800
LOGICAL_HEIGHT = 480
VALID_ROTATIONS = ("auto", "0", "90", "180", "270")


def parse_rotation(value: str | None) -> str:
    raw = (value or "auto").strip().lower()
    if raw in VALID_ROTATIONS:
        return raw
    if raw.endswith("deg"):
        raw = raw[:-3]
    if raw in {"0", "90", "180", "270"}:
        return raw
    return "auto"


def resolve_rotation(setting: str, native_width: int, native_height: int) -> int:
    """Return clockwise degrees applied to the 800×480 canvas.

    ``auto`` rotates 90° when the native KMSDRM mode is portrait
    (width < height), which is how the HyperPixel 4.0 comes up (480×800).
    """
    parsed = parse_rotation(setting)
    if parsed == "auto":
        return 90 if native_width < native_height else 0
    return int(parsed)


def logical_size(native_width: int, native_height: int, rotation: int) -> tuple[int, int]:
    if rotation in {90, 270}:
        return native_height, native_width
    return native_width, native_height


def native_to_logical(
    native_x: float,
    native_y: float,
    native_width: int,
    native_height: int,
    rotation: int,
) -> tuple[int, int]:
    """Map a native display / Goodix pixel into logical UI coordinates.

    ``rotation`` is the clockwise turn applied when presenting the logical
    canvas on the native framebuffer, so this is the exact inverse.
    """
    rotation = rotation % 360
    max_x = max(0, native_width - 1)
    max_y = max(0, native_height - 1)
    nx = min(max(native_x, 0.0), float(max_x if native_width else 0))
    ny = min(max(native_y, 0.0), float(max_y if native_height else 0))

    if rotation == 90:
        logical_x = ny
        logical_y = max_x - nx
    elif rotation == 180:
        logical_x = max_x - nx
        logical_y = max_y - ny
    elif rotation == 270:
        logical_x = max_y - ny
        logical_y = nx
    else:
        logical_x = nx
        logical_y = ny
    return int(round(logical_x)), int(round(logical_y))


def logical_to_native(
    logical_x: float,
    logical_y: float,
    native_width: int,
    native_height: int,
    rotation: int,
) -> tuple[int, int]:
    """Forward mapping used by tests to prove the touch inverse."""
    rotation = rotation % 360
    log_w, log_h = logical_size(native_width, native_height, rotation)
    max_lx = max(0, log_w - 1)
    max_ly = max(0, log_h - 1)
    lx = min(max(logical_x, 0.0), float(max_lx if log_w else 0))
    ly = min(max(logical_y, 0.0), float(max_ly if log_h else 0))

    if rotation == 90:
        native_x = (native_width - 1) - ly
        native_y = lx
    elif rotation == 180:
        native_x = (native_width - 1) - lx
        native_y = (native_height - 1) - ly
    elif rotation == 270:
        native_x = ly
        native_y = (native_height - 1) - lx
    else:
        native_x = lx
        native_y = ly
    return int(round(native_x)), int(round(native_y))


def finger_to_native(norm_x: float, norm_y: float, native_width: int, native_height: int) -> tuple[float, float]:
    return norm_x * native_width, norm_y * native_height
