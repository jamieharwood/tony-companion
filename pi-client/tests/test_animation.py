import math

from tony_companion.ui.face import (
    BODY_CONTOUR,
    FaceAvatar,
    blink_amount,
    compute_pose,
    idle_look,
    idle_move_at,
    impulse_pose,
)


def test_contour_stays_efficient_and_faithful():
    assert 44 <= len(BODY_CONTOUR) <= 56


def test_idle_cycles_varied_mini_moves():
    names = {idle_move_at(t)[0] for t in (0.4, 3.1, 5.8, 8.0, 10.4, 13.0)}
    assert names == {"breathe", "hop", "look", "wink", "double_blink", "squint"}


def test_idle_hop_look_and_wink_have_range():
    hop = compute_pose("idle", "neutral", 0.0, 2.68)
    rest = compute_pose("idle", "neutral", 0.0, 0.4)
    assert hop["y"] < rest["y"] - 10
    look = compute_pose("idle", "neutral", 0.0, 5.9)
    assert abs(look["gaze_x"]) > 0.6
    assert abs(look["angle"]) >= math.radians(16)
    wink = compute_pose("idle", "neutral", 0.0, 8.0)
    assert wink["move"] == "wink"
    assert wink["eye_style"] == "wink"


def test_state_change_impulse_is_snappy():
    hop, sx, sy = impulse_pose(0.08)
    assert hop > 8
    popped = compute_pose("listening", "neutral", 0.2, 0.2, impulse_age=0.08)
    settled = compute_pose("listening", "neutral", 0.2, 0.2, impulse_age=1.0)
    assert popped["y"] < settled["y"] - 6
    avatar = FaceAvatar()
    avatar.update(0.016, state="idle")
    avatar.update(0.016, state="listening")
    assert avatar.impulse_age == 0.0


def test_listening_thinking_speaking_error_are_expressive():
    listening = compute_pose("listening", "neutral", 0.7, 0.3)
    assert listening["eye_wide"] > 1.15
    assert listening["angle"] < 0
    thinking = compute_pose("thinking", "thinking", 0.1, 0.4)
    assert abs(thinking["angle"]) > math.radians(8)
    speaking = compute_pose("speaking", "happy", 0.9, 1.2)
    assert speaking["eye_style"] in {"happy", "wide"}
    error = compute_pose("error", "alert", 0.0, 0.05)
    assert abs(error["angle"]) > math.radians(10)
    assert error["eye_open"] < 0.6


def test_blink_and_look_helpers_still_work():
    assert 0.0 <= blink_amount(0.4) <= 1.0
    left = idle_look(5.4)
    right = idle_look(6.3)
    assert left[0] < -0.4
    assert right[0] > 0.4
