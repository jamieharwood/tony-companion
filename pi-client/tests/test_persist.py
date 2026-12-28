from pathlib import Path

from tony_companion.persist import load_style, save_style


def test_style_roundtrip(tmp_path: Path):
    path = tmp_path / "state.json"
    save_style(path, "orb")
    assert load_style(path) == "orb"
    save_style(path, "face")
    assert load_style(path, "orb") == "face"
