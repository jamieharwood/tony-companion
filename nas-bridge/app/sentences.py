"""Split spoken replies into sentence chunks without breaking abbreviations or decimals."""

from __future__ import annotations

import re

_PLACEHOLDER = "\u0000"
_ABBREVIATIONS = (
    "mr",
    "mrs",
    "ms",
    "miss",
    "dr",
    "prof",
    "sr",
    "jr",
    "st",
    "vs",
    "etc",
    "approx",
    "e.g",
    "i.e",
    "a.m",
    "p.m",
    "u.s",
    "u.k",
)
_ABBREV_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(item) for item in _ABBREVIATIONS) + r")\.",
    re.IGNORECASE,
)
_DECIMAL_RE = re.compile(r"(\d)\.(\d)")
_SENTENCE_RE = re.compile(r".+?(?:[.!?]+[\"')\]]*)(?=\s+|$)|.+$")


def split_sentences(text: str) -> list[str]:
    """Return sentence chunks. Single-sentence replies stay as one item."""
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return []

    protected = _DECIMAL_RE.sub(rf"\1{_PLACEHOLDER}\2", cleaned)
    protected = _ABBREV_RE.sub(lambda match: match.group(0).replace(".", _PLACEHOLDER), protected)

    chunks: list[str] = []
    for match in _SENTENCE_RE.finditer(protected):
        piece = match.group(0).replace(_PLACEHOLDER, ".").strip()
        if piece:
            chunks.append(piece)
    return chunks or [cleaned]
