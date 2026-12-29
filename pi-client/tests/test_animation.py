import math

from tony_companion.ui.face import (
    BODY_CONTOUR,
    FaceAvatar,
    blink_amount,
    compute_pose,
    idle_look,
    idle_move_at,
    impulse_pose,
    resolve_animation_level,
)


def test_contour_stays_efficient_and_faithful():
    assert 44 <= len(BODY_CONTOUR) <= 56


def test_idle_cycles_varied_mini_moves():
    names = {idle_move_at(t)[0] for t in (0.4, 3.1, 5.8, 8.4, 10.8, 12.2, 14.2, 16.0, 18.2, 21.5)}
    assert names == {
        "breathe",
        "hop",
        "slide",
        "look",
        "spin",
        "wink",
        "flip",
        "double_blink",
        "squint",
        "sway",
    }


def test_idle_hop_look_and_wink_have_range():
    hop = compute_pose("idle", "neutral", 0.0, 2.68)
    rest = compute_pose("idle", "neutral", 0.0, 0.4)
    assert hop["y"] < rest["y"] - 10
    look = compute_pose("idle", "neutral", 0.0, 8.5)
    assert abs(look["gaze_x"]) > 0.6
    assert abs(look["angle"]) >= math.radians(16)
    wink = compute_pose("idle", "neutral", 0.0, 12.0)
    assert wink["move"] == "wink"
    assert wink["eye_style"] == "wink"


def test_state_change_impulse_is_snappy():
    hop, sx, sy = impulse_pose(0.08)
    assert hop > 8
    popped = compute_pose("idle", "neutral", 0.0, 0.4, impulse_age=0.08)
    settled = compute_pose("idle", "neutral", 0.0, 0.4, impulse_age=1.0)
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
    left = idle_look(8.0)
    right = idle_look(8.9)
    assert left[0] < -0.4
    assert right[0] > 0.4


def test_lively_idle_slides_spins_and_flips():
    left = compute_pose("idle", "neutral", 0.0, 5.0)
    right = compute_pose("idle", "neutral", 0.0, 7.3)
    assert left["move"] == "slide"
    assert right["move"] == "slide"
    assert right["x"] - left["x"] > 48

    spin = compute_pose("idle", "neutral", 0.0, 10.9)
    assert spin["move"] == "spin"
    assert abs(spin["angle"]) > math.radians(80)

    flip = compute_pose("idle", "neutral", 0.0, 14.3)
    assert flip["move"] == "flip"
    assert flip["scale_x"] < 0.0


def test_state_motion_is_livelier_than_calm():
    rich_think = compute_pose("thinking", "thinking", 0.1, 0.0, animation_level="rich")
    pi3_think = compute_pose("thinking", "thinking", 0.1, 0.0, animation_level="pi3")
    calm_think = compute_pose("thinking", "thinking", 0.1, 0.0, animation_level="calm")
    assert abs(rich_think["x"]) > abs(pi3_think["x"])
    assert abs(pi3_think["x"]) > abs(calm_think["x"]) + 4

    wake = compute_pose("listening", "neutral", 0.2, 0.2, impulse_age=0.18, animation_level="rich")
    settled = compute_pose("listening", "neutral", 0.2, 0.2, impulse_age=1.0, animation_level="rich")
    assert wake["move"] == "listen_spin"
    assert abs(wake["angle"] - settled["angle"]) > math.radians(40)

    speaking = compute_pose("speaking", "happy", 0.9, 1.2, animation_level="rich")
    quiet = compute_pose("speaking", "neutral", 0.1, 1.2, animation_level="rich")
    assert speaking["scale_x"] * speaking["scale_y"] > 0
    assert abs(speaking["y"]) > abs(quiet["y"]) - 1
    assert speaking["y"] >= -34.0
    assert abs(speaking["scale_y"]) <= 1.24

    happy = compute_pose("idle", "happy", 0.0, 0.4, happy_flip_age=0.2, animation_level="rich")
    assert happy["move"] == "happy_flip"


def test_pi3_keeps_spins_and_flips():
    spin = compute_pose("idle", "neutral", 0.0, 10.9, animation_level="pi3")
    flip = compute_pose("idle", "neutral", 0.0, 14.3, animation_level="pi3")
    left = compute_pose("idle", "neutral", 0.0, 5.0, animation_level="pi3")
    right = compute_pose("idle", "neutral", 0.0, 7.3, animation_level="pi3")
    assert spin["move"] == "spin"
    assert abs(spin["angle"]) > math.radians(80)
    assert flip["move"] == "flip"
    assert flip["scale_x"] < 0.0
    assert right["x"] - left["x"] > 30


def test_animation_level_off_and_aliases():
    assert resolve_animation_level("") == "rich"
    assert resolve_animation_level("lively") == "rich"
    assert resolve_animation_level("pi5") == "rich"
    assert resolve_animation_level("PI3") == "pi3"
    assert resolve_animation_level("LOW") == "pi3"
    assert resolve_animation_level("disabled") == "off"
    frozen = compute_pose("idle", "neutral", 0.0, 10.9, animation_level="off")
    assert frozen["x"] == 0.0
    assert frozen["angle"] == 0.0
    avatar = FaceAvatar(animation_level="calm")
    assert avatar.animation_level == "calm"
    avatar.update(0.016, state="idle", mood="happy")
    assert avatar.happy_flip_age == 0.0
