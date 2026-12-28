from tony_companion.ui.layout import hit_test


def test_hit_testing_covers_touch_targets():
    assert hit_test(40, 30) == "mute"
    assert hit_test(720, 30) == "style"
    assert hit_test(400, 440) == "talk"
    assert hit_test(400, 214) == "avatar"
    assert hit_test(10, 470) is None
