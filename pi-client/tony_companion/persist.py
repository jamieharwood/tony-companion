"""Persist the selected avatar style across reboots."""

from __future__ import annotations

import json
from pathlib import Path


def load_style(path: Path, fallback: str = "face") -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return fallback if fallback in {"face", "orb"} else "face"
    style = str(data.get("avatar_style") or fallback).lower()
    return style if style in {"face", "orb"} else "face"


def save_style(path: Path, style: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"avatar_style": style if style in {"face", "orb"} else "face"}
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
