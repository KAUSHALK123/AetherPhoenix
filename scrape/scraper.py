"""Structured Web Scraper with robots.txt etiquette, pagination, and CSV/JSON export."""

from __future__ import annotations

import asyncio
import csv
import json
import re
import time
import urllib.robotparser
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from browser_engine.adapter import BrowserAdapter


def check_robots_allowed(url: str, user_agent: str = "AetherPhoenixBot") -> bool:
    """Checks robots.txt for `url`; returns False only if explicitly disallowed."""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return True
        rp = urllib.robotparser.RobotFileParser()
        rp.set_url(f"{parsed.scheme}://{parsed.netloc}/robots.txt")
        rp.read()
        return rp.can_fetch(user_agent, url)
    except Exception:
        return True


async def scrape_structured_items(
    adapter: BrowserAdapter,
    max_pages: int = 2,
    max_items: int = 100,
    delay_s: float = 1.2,
    workspace_dir: str | Path = "workspace/scrapes",
) -> dict[str, Any]:
    page = adapter.page
    if page is None or page.is_closed():
        return {"ok": False, "error": "No active browser page"}

    cur_url = page.url
    if not check_robots_allowed(cur_url):
        return {"ok": False, "error": f"Disallowed by robots.txt for {cur_url}"}

    rows: list[dict[str, Any]] = []
    for pg_idx in range(max_pages):
        if len(rows) >= max_items:
            break
        extracted = await page.evaluate(
            """() => {
                const out = [];
                const cards = document.querySelectorAll('article.product_pod, .product_pod, ytd-video-renderer, table tbody tr, .s-result-item[data-asin], .item, .card');
                for (const c of cards) {
                    const a = c.querySelector('h3 a, h2 a, a[title], a[href]');
                    const title = (a ? (a.getAttribute('title') || a.innerText) : (c.querySelector('td, h3, h2')?.innerText || '')).replace(/\\s+/g, ' ').trim();
                    if (!title) continue;
                    const priceEl = c.querySelector('.price_color, .a-price .a-offscreen, .price, [class*="price"]');
                    const price = priceEl ? priceEl.innerText.trim() : '';
                    const rateEl = c.querySelector('.star-rating, [aria-label*="star" i], [class*="rating"]');
                    let rating = '';
                    if (rateEl) {
                        rating = rateEl.getAttribute('aria-label') || rateEl.className || rateEl.innerText || '';
                    }
                    const link = a && a.href ? a.href : location.href;
                    out.push({ title, price, rating: rating.trim(), url: link });
                }
                return out;
            }"""
        )
        for r in extracted or []:
            if len(rows) >= max_items:
                break
            rows.append(r)

        if pg_idx + 1 < max_pages and len(rows) < max_items:
            try:
                nxt = page.locator('li.next a, a:has-text("Next"), button:has-text("Next")').first
                if await nxt.is_visible(timeout=1000):
                    await asyncio.sleep(delay_s)
                    await nxt.click()
                    await page.wait_for_load_state("domcontentloaded", timeout=10000)
                else:
                    break
            except Exception:
                break

    site = re.sub(r"[^a-z0-9]+", "_", (urlparse(cur_url).hostname or "page").lower()).strip("_")
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = Path(workspace_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{site}_{ts}.json"
    csv_path = out_dir / f"{site}_{ts}.csv"

    json_path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["title", "price", "rating", "url"])
        writer.writeheader()
        writer.writerows(rows)

    missing_counts = {
        k: sum(1 for r in rows if not str(r.get(k) or "").strip())
        for k in ("title", "price", "rating", "url")
    }
    return {
        "ok": True,
        "status": "COMPLETED",
        "row_count": len(rows),
        "missing_counts": missing_counts,
        "preview_rows": rows[:10],
        "json_path": str(json_path),
        "csv_path": str(csv_path),
    }
