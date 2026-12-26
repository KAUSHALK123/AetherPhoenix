from __future__ import annotations

import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

from forms.slot_extractor import extract_and_validate_slots
from forms.universal_scanner import is_usable_label, scan_all_questions


def test_gform_like_scanner_and_reverse_order_slot_matching() -> None:
    fixture = Path("tests/fixtures/gform_like.html").resolve()
    assert fixture.exists()

    async def _run() -> dict:
        async with async_playwright() as p:
            b = await p.chromium.launch(headless=True)
            page = await b.new_page()
            await page.goto(fixture.as_uri())
            res = await scan_all_questions(page)
            await b.close()
            return res

    res = asyncio.run(_run())
    titles = [q["title"] for q in res["questions"]]
    assert "Which Year" in titles
    assert "Phone" in titles
    assert "Location" in titles
    assert "Email" in titles

    # Reverse order: Location value given first, Phone digits second -> must land in right fields
    fields = [
        {"id": q["title"].lower(), "label": q["title"], "type": q["kind"], "unusable_label": q["unusable_label"]}
        for q in res["questions"]
        if q["kind"] != "single-choice"
    ]
    mapped = extract_and_validate_slots("Bangalore, 1234567890", fields)
    assert mapped["mapped"].get("phone") == "1234567890"
    assert mapped["mapped"].get("location") == "Bangalore"


def test_unusable_label_never_filled_and_mutation_catches_bug() -> None:
    assert not is_usable_label("text")
    assert not is_usable_label("Your answer")
    # Mutation: if scanner returns generic "text" titles, slot_extractor MUST refuse to fill
    broken_fields = [
        {"id": "f1", "label": "text", "type": "text", "unusable_label": True},
        {"id": "f2", "label": "text", "type": "text", "unusable_label": True},
    ]
    res = extract_and_validate_slots("Bangalore, 1234567890", broken_fields)
    assert res["mapped"] == {}
