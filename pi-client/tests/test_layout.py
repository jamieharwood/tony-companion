from tony_companion.ui.layout import SPEAKER_MUTE_RECT, TALK_RECT, hit_test


def test_hit_testing_covers_touch_targets():
    assert hit_test(40, 30) == "mute"
    assert hit_test(720, 30) == "style"
    assert hit_test(400, 440) == "talk"
    assert hit_test(400, 214) == "avatar"
    assert hit_test(10, 470) is None


def test_speaker_mute_button_is_finger_friendly_and_hittable():
    mx, my, mw, mh = SPEAKER_MUTE_RECT
    tx, ty, tw, th = TALK_RECT
    assert mh >= 48
    assert th >= 48
    assert mw >= 48
    assert tw >= 48
    assert mx + mw < tx
    center = (mx + mw // 2, my + mh // 2)
    assert hit_test(*center) == "speaker_mute"
    assert hit_test(mx, my) == "speaker_mute"
    assert hit_test(mx + mw, my + mh) == "speaker_mute"
    assert hit_test(tx + tw // 2, ty + th // 2) == "talk"
