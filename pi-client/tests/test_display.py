from tony_companion.ui.display import (
    logical_size,
    logical_to_native,
    native_to_logical,
    parse_rotation,
    resolve_rotation,
)


def test_auto_rotation_for_hyperpixel_portrait():
    assert parse_rotation(None) == "auto"
    assert parse_rotation("AUTO") == "auto"
    assert resolve_rotation("auto", 480, 800) == 90
    assert resolve_rotation("auto", 800, 480) == 0
    assert resolve_rotation("270", 480, 800) == 270
    assert logical_size(480, 800, 90) == (800, 480)
    assert logical_size(800, 480, 0) == (800, 480)


def test_touch_mapping_roundtrip_for_each_rotation():
    cases = (
        (800, 480, 0),
        (480, 800, 90),
        (800, 480, 180),
        (480, 800, 270),
    )
    samples = ((0, 0), (10, 20), (400, 214), (799, 479), (720, 30), (40, 30))
    for native_w, native_h, rotation in cases:
        log_w, log_h = logical_size(native_w, native_h, rotation)
        for lx, ly in samples:
            if lx >= log_w or ly >= log_h:
                continue
            nx, ny = logical_to_native(lx, ly, native_w, native_h, rotation)
            rx, ry = native_to_logical(nx, ny, native_w, native_h, rotation)
            assert (rx, ry) == (lx, ly)


def test_hyperpixel_corners_map_to_landscape_ui():
    # Clockwise 90°: native top-left is logical bottom-left after inverse? 
    # Presenting landscape canvas with CW 90 puts logical top-left at native top-right.
    nx, ny = logical_to_native(0, 0, 480, 800, 90)
    assert (nx, ny) == (479, 0)
    assert native_to_logical(479, 0, 480, 800, 90) == (0, 0)
    assert native_to_logical(0, 0, 480, 800, 90) == (0, 479)
    # Talk button centre on the logical 800×480 UI.
    talk_native = logical_to_native(400, 440, 480, 800, 90)
    assert native_to_logical(*talk_native, 480, 800, 90) == (400, 440)
