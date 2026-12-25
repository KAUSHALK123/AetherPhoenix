"""Benchmark tests for Capabilities 1-4 (Grounding, Research, Scraping, Comparison)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from browser_engine.adapter import BrowserAdapter
from compare.comparator import rank_candidates
from grounding.guard import Evidence, synthesize_grounded
from llm_planner.providers import MockLLMProvider
from scrape.scraper import scrape_structured_items


SCRAPE_FIXTURE_HTML = """<!doctype html><html><body>
  <article class="product_pod">
    <h3><a title="Book Alpha" href="#b1">Book Alpha</a></h3>
    <p class="price_color">£19.99</p>
    <p class="star-rating Four"></p>
  </article>
  <article class="product_pod">
    <h3><a title="Book Beta" href="#b2">Book Beta</a></h3>
    <p class="price_color">£35.00</p>
    <p class="star-rating Five"></p>
  </article>
  <article class="product_pod">
    <h3><a title="Book Gamma" href="#b3">Book Gamma</a></h3>
    <p class="price_color">£12.50</p>
    <p class="star-rating Five"></p>
  </article>
</body></html>"""


@pytest.mark.asyncio
async def test_scrape_and_compare_benchmark(tmp_path: Path) -> None:
    html_p = tmp_path / "books.html"
    html_p.write_text(SCRAPE_FIXTURE_HTML, encoding="utf-8")
    adapter = BrowserAdapter(headless=True)
    try:
        await adapter.open(f"file:///{html_p.as_posix()}")
        res = await scrape_structured_items(adapter, max_pages=1, workspace_dir=tmp_path / "scrapes")
        assert res["ok"] is True
        assert res["row_count"] == 3
        assert Path(res["csv_path"]).exists()
        assert Path(res["json_path"]).exists()

        ranked = rank_candidates(res["preview_rows"], max_price=30.0, min_rating=4.0, export_dir=tmp_path / "compare")
        assert len(ranked) == 2
        assert ranked[0]["title"] == "Book Gamma"
        assert ranked[1]["title"] == "Book Alpha"
    finally:
        await adapter.close()


def test_comparison_keeps_null_values_as_not_found(tmp_path: Path) -> None:
    ranked = rank_candidates([{"title": "Monitor X", "price": None, "rating": "4.2", "url": "https://x.test"}], export_dir=tmp_path)
    assert ranked[0]["parsed_price"] is None
    assert "not found" in (tmp_path / "comparison.csv").read_text(encoding="utf-8")
