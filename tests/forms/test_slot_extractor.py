from __future__ import annotations

from forms.slot_extractor import extract_and_validate_slots


FIELDS = [
    {"id": "name", "label": "Name", "type": "text"},
    {"id": "email", "label": "Email", "type": "email"},
    {"id": "phone", "label": "Phone", "type": "tel"},
]


def test_multi_detail_valid() -> None:
    res = extract_and_validate_slots("my name is kk and email is kk@test.com", FIELDS)
    assert res["mapped"] == {"name": "kk", "email": "kk@test.com"}
    assert res["invalid"] == {}


def test_multi_detail_invalid_email_flagged() -> None:
    res = extract_and_validate_slots("my name is kk and email is kktest@123", FIELDS)
    assert res["mapped"] == {"name": "kk"}
    assert "email" in res["invalid"]
    assert "no domain" in res["invalid"]["email"].lower()


def test_positional_mapping_by_type() -> None:
    res = extract_and_validate_slots("kk, kk@test.com, 9999999999", FIELDS)
    assert res["mapped"] == {"name": "kk", "email": "kk@test.com", "phone": "9999999999"}


def test_nonexistent_field_ignored_and_reported() -> None:
    res = extract_and_validate_slots("my nickname is ghost", FIELDS)
    assert res["mapped"] == {}
    assert "nickname=ghost" in res["unmapped_values"]
