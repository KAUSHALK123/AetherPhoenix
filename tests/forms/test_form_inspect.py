from __future__ import annotations

import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

from forms.inspector import inspect_form_readonly


def test_inspect_form_readonly_on_fixture() -> None:
    fixture = Path("tests/fixtures/form.html").resolve()
    assert fixture.exists(), "tests/fixtures/form.html must exist"

    async def _run() -> dict:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.goto(fixture.as_uri())
            res = await inspect_form_readonly(page, highlight_green=False)
            await browser.close()
            return res

    res = asyncio.run(_run())
    assert res["count"] >= 5
    labels = [f["label"].lower() for f in res["fields"]]
    assert any("name" in l for l in labels)
    assert any(f["disabled"] for f in res["fields"])
    assert any(f["hidden"] for f in res["fields"])
    # Never includes values from password or any fields
    for f in res["fields"]:
        assert "value" not in f
