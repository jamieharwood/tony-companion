from tony_companion.audio import AudioDevice, classify_device_name, select_device


def _devices() -> list[AudioDevice]:
    return [
        AudioDevice(0, "bcm2835 Headphones", 0, 2, "ALSA", "other"),
        AudioDevice(1, "USB Audio Device", 1, 2, "ALSA", "other"),
        AudioDevice(2, "CA Essential SP", 1, 2, "BlueZ", "bluetooth"),
        AudioDevice(3, "CA Essential SP-2000 USB Audio", 1, 2, "ALSA", "usb"),
    ]


def test_usb_sp2000_outranks_bluetooth_and_default():
    devices = _devices()
    chosen_in = select_device(devices, for_input=True)
    chosen_out = select_device(devices, for_input=False)
    assert chosen_in is not None and chosen_in.index == 3
    assert chosen_out is not None and chosen_out.index == 3


def test_bluetooth_used_when_usb_absent():
    devices = [device for device in _devices() if device.kind != "usb"]
    chosen = select_device(devices, for_input=True)
    assert chosen is not None
    assert chosen.kind == "bluetooth"
    assert "CA Essential SP" in chosen.name


def test_classify_usb_and_bluetooth_names():
    assert classify_device_name("CA Essential SP-2000", "USB Audio") == "usb"
    assert classify_device_name("SP-2000", "ALSA") == "usb"
    assert classify_device_name("CA Essential SP", "BlueZ") == "bluetooth"
    assert classify_device_name("bcm2835 Headphones", "ALSA") == "other"


def test_preferred_override_matches_name_or_index():
    devices = _devices()
    chosen = select_device(devices, for_input=False, preferred="Headphones")
    assert chosen is not None and chosen.index == 0
