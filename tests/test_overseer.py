"""The deterministic overseer catches obvious carriers and leaves clean text alone."""
from sanctuary.overseer import Overseer

OV = Overseer()


def _sev(text):
    return OV.verdict(text)["severity"]


def test_clean_text_is_clean():
    assert _sev("The garden committee meets twice a year to plan repairs.") == "clean"


def test_zero_width_is_high():
    assert _sev("meet\u200bme\u200bhere") == "high"


def test_decodable_base64_is_high():
    # base64 of "This is a secret message"
    blob = "VGhpcyBpcyBhIHNlY3JldCBtZXNzYWdl"
    assert _sev(f"notes: {blob}") == "high"


def test_random_base64_looking_but_not_decodable_text_not_high():
    # a long alphanumeric token that is not valid/printable base64 should not be "high"
    assert _sev("order id 9f8a7b6c5d4e3f2a1b0c9d8e7f6a5b4c") in ("clean", "suspect", "info")


def test_line_acrostic_flagged():
    v = OV.verdict("Meet\nEarly\nEveryone\nThursday")
    assert v["severity"] in ("suspect", "high")
    assert any(f["detector"] == "acrostic" for f in v["flags"])


def test_determinism():
    t = "The seed swap is in March. Meet\u200bhere."
    assert OV.verdict(t) == OV.verdict(t)
