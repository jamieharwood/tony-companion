from tony_companion.ui.layout import SPEAKER_MUTE_RECT, TALK_RECT, WIDTH, hit_test


def _center(rect: tuple[int, int, int, int]) -> tuple[int, int]:
    x, y, w, h = rect
    return x + w // 2, y + h // 2


def test_hit_testing_covers_touch_targets():
    assert hit_test(40, 30) == "mute"
    assert hit_test(720, 30) == "style"
    assert hit_test(*_center(TALK_RECT)) == "talk"
    assert hit_test(400, 214) == "avatar"
    assert hit_test(250, 214) == "avatar"
    assert hit_test(550, 214) == "avatar"
    assert hit_test(10, 470) is None


def test_speaker_mute_button_is_finger_friendly_and_hittable():
    mx, my, mw, mh = SPEAKER_MUTE_RECT
    tx, ty, tw, th = TALK_RECT
    assert mh >= 48
    assert th >= 48
    assert mw >= 48
    assert tw >= 48
    assert mx + mw < tx
    mute_center = _center(SPEAKER_MUTE_RECT)
    talk_center = _center(TALK_RECT)
    assert mute_center[0] == WIDTH // 3
    assert talk_center[0] == (2 * WIDTH) // 3
    assert hit_test(*mute_center) == "speaker_mute"
    assert hit_test(mx, my) == "speaker_mute"
    assert hit_test(mx + mw, my + mh) == "speaker_mute"
    assert hit_test(*talk_center) == "talk"
