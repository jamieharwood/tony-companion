from __future__ import annotations

from app.sentences import split_sentences


def test_single_sentence_stays_one_chunk():
    assert split_sentences("Lamp is on.") == ["Lamp is on."]
    assert split_sentences("Ready") == ["Ready"]
    assert split_sentences("  Hello there!  ") == ["Hello there!"]


def test_splits_on_sentence_boundaries():
    assert split_sentences("The lamp is on. The room is warm.") == [
        "The lamp is on.",
        "The room is warm.",
    ]
    assert split_sentences("Are you there? Yes I am! Good.") == [
        "Are you there?",
        "Yes I am!",
        "Good.",
    ]


def test_does_not_split_decimals():
    assert split_sentences("The temperature is 21.5 degrees. All good.") == [
        "The temperature is 21.5 degrees.",
        "All good.",
    ]
    assert split_sentences("Pi is 3.14 approximately.") == ["Pi is 3.14 approximately."]


def test_does_not_split_common_abbreviations():
    assert split_sentences("Dr. Smith is here. Please wait.") == [
        "Dr. Smith is here.",
        "Please wait.",
    ]
    assert split_sentences("Ask Mr. Jones, Mrs. Patel, and Ms. Cole.") == [
        "Ask Mr. Jones, Mrs. Patel, and Ms. Cole."
    ]
    assert split_sentences("Use e.g. the desk lamp. Then stop.") == [
        "Use e.g. the desk lamp.",
        "Then stop.",
    ]


def test_keeps_closing_quotes_with_sentence():
    assert split_sentences('He said "Ready." Then he left.') == [
        'He said "Ready."',
        "Then he left.",
    ]


def test_empty_text_returns_empty_list():
    assert split_sentences("") == []
    assert split_sentences("   ") == []
