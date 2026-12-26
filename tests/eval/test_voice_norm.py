from __future__ import annotations

from aetherphoenix.voice_norm import clean_voice_intent, normalize_voice_input


def test_voice_norm_spoken_email_and_phone() -> None:
    em = normalize_voice_input("k k test at the rate of gmail dot com", field_type="email")
    assert em["normalized_text"] == "kktest@gmail.com"
    assert em["confidence"] >= 0.9

    ph = normalize_voice_input("double nine triple five oh one two three", field_type="tel")
    assert ph["normalized_text"] == "995550123"
    assert ph["confidence"] >= 0.9


def test_voice_norm_general_command_preserves_at_and_strips_fillers() -> None:
    res = normalize_voice_input("umm open youtube and uh search machine learning")
    assert res["normalized_text"] == "open youtube and search machine learning"
    assert clean_voice_intent("uh look at the second video") == "look at the second video"
